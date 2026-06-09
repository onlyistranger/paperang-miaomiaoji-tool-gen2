"""
消息处理和蓝牙通信模块
负责与喵喵机打印机的串口通信、数据包封装、命令发送等核心功能
"""
from image_process import TextConverter, ImageConverter
import struct, zlib, logging
import os
import sys
from const import BtCommandByte
import serial
import time

# 全局变量：图像处理模式
image_process_mode = "floyd"  # 默认使用Floyd-Steinberg扩散模式


class BtManager:
    """蓝牙（串口）通信管理器
    
    负责与喵喵机打印机建立串口连接、发送命令、接收响应等功能
    实现了完整的通信协议，包括数据包封装、CRC校验、分包传输等
    """
    max_send_msg_length = 1008  # 单次发送最大长度（字节）
    max_recv_msg_length = 1024  # 单次接收最大长度（字节）
    standardKey = 0x00000000    # 标准CRC密钥（默认）

    def __init__(self, cfg):
        """初始化蓝牙管理器
        
        Args:
            cfg: 配置字典，包含serial_port、baudrate、timeout等
        """
        self.crckeyset = False  # CRC密钥是否已设置
        self.cfg = cfg
        self.connected = True if self.connect() else False

    def connect(self):
        """连接打印机串口
        
        Returns:
            bool: 连接成功返回True，失败返回False
        """
        try:
            self.sock = serial.Serial(
                self.cfg["serial_port"],           # 串口名称（如COM10）
                self.cfg.get("baudrate", 115200),  # 波特率
                timeout=self.cfg.get("timeout", 1) # 超时时间
            )
            return True
        except Exception as e:
            logging.error(f"串口连接失败: {e}")
            return False

    def disconnect(self):
        """断开串口连接"""
        try:
            self.sock.close()
        except:
            pass
        logging.info("Disconnected.")

    def sendMsgAllPackage(self, msg):
        """发送完整消息（自动分包）
        
        Args:
            msg: 要发送的字节数据
            
        Returns:
            int: 已发送的字节数
        """
        sent_len = 0
        # 按最大发送长度分包发送
        for i in range(0, len(msg), self.max_send_msg_length):
            sent_len += self.sock.write(msg[i:i+self.max_send_msg_length])

    def crc32(self, content):
        """计算CRC32校验和
        
        Args:
            content: 要计算校验和的字节数据
            
        Returns:
            int: CRC32校验值
        """
        return zlib.crc32(content, self.crcKey if self.crckeyset else self.standardKey)

    def packPerBytes(self, bytes, control_command, i):
        """封装单个数据包
        
        将数据按照协议格式封装成完整的数据包
        格式: STX + Command + Index + Length + Payload + CRC32 + ETX
        
        Args:
            bytes: 有效载荷数据
            control_command: 控制命令字节
            i: 数据包索引（用于分包传输）
            
        Returns:
            bytes: 封装后的完整数据包
        """
        # STX(0x02) + Command + Index
        result = struct.pack('<BBB', 2, control_command, i)
        # Payload Length (小端序，2字节)
        result += struct.pack('<H', len(bytes))
        # Payload数据
        result += bytes
        # CRC32校验和（4字节）
        result += struct.pack('<I', self.crc32(bytes))
        # ETX(0x03)
        result += struct.pack('<B', 3)
        return result

    def addBytesToList(self, bytes):
        """将数据分割为多个块
        
        Args:
            bytes: 要分割的字节数据
            
        Returns:
            list: 分割后的数据块列表
        """
        length = self.max_send_msg_length
        result = [bytes[i:i+length] for i in range(0, len(bytes), length)]
        return result

    def sendToBt(self, allbytes, control_command, need_reply=True):
        """发送数据到打印机
        
        自动分包、封装并发送数据
        
        Args:
            allbytes: 要发送的完整数据
            control_command: 控制命令字节
            need_reply: 是否需要等待回复
            
        Returns:
            接收到的响应数据（如果need_reply为True）
        """
        bytes_list = self.addBytesToList(allbytes)
        for i, bytes in enumerate(bytes_list):
            tmp = self.packPerBytes(bytes, control_command, i)
            self.sendMsgAllPackage(tmp)
        if need_reply:
            return self.recv()

    def recv(self):
        """接收打印机响应
        
        Returns:
            接收到的数据
        """
        pass

    def resultParser(self, data):
        """解析响应数据包
        
        Args:
            data: 接收到的原始数据
            
        Returns:
            list: 解析后的信息对象列表
        """
        base = 0
        res = []
        while base < len(data) and data[base] == '\x02':
            class Info(object):
                def __str__(self):
                    return "\nControl command: %s(%s)\nPayload length: %d\nPayload(hex): %s" % (
                        self.command, BtCommandByte.findCommand(self.command)
                        , self.payload_length, self.payload.encode('hex')
                    )
            info = Info()
            _, info.command, _, info.payload_length = struct.unpack('<BBBH', data[base:base+5])
            info.payload = data[base + 5: base + 5 + info.payload_length]
            info.crc32 = data[base + 5 + info.payload_length: base + 9 + info.payload_length]
            base += 10 + info.payload_length
            res.append(info)
        return res

    def registerCrcKeyToBt(self):
        """注册CRC密钥到打印机
        
        发送固定的魔术值来注册CRC密钥
        魔术值: 0x219576351cdf4421
        """
        self.sendMsgAllPackage(bytes.fromhex("0218000400219576351cdf442103"))

    def sendPaperTypeToBt(self, paperType=0):
        """设置纸张类型
        
        Args:
            paperType: 纸张类型代码（默认0）
        """
        msg = struct.pack('<B', paperType)
        self.sendToBt(msg, BtCommandByte.PRT_SET_PAPER_TYPE)

    def sendPowerOffTimeToBt(self, poweroff_time=0):
        """设置自动关机时间
        
        Args:
            poweroff_time: 自动关机时间（秒），0表示不自动关机
        """
        msg = struct.pack('<H', poweroff_time)
        self.sendToBt(msg, BtCommandByte.PRT_SET_POWER_DOWN_TIME)

    def sendImageToBt(self, binary_img):
        """发送图像数据到打印机并打印
        
        Args:
            binary_img: 二进制图像数据（已处理为576宽的位图）
        """
        self.sendPaperTypeToBt()  # 先设置纸张类型
        msg = binary_img
        self.sendToBt(msg, BtCommandByte.PRT_PRINT_DATA, need_reply=False)

    def sendSelfTestToBt(self):
        """打印自检页"""
        msg = struct.pack('<B', 0)
        self.sendToBt(msg, BtCommandByte.PRT_PRINT_TEST_PAGE)

    def sendDensityToBt(self, density):
        """设置打印浓度
        
        Args:
            density: 浓度值 (0-255)，推荐80-120
        """
        msg = struct.pack('<B', density)
        self.sendToBt(msg, BtCommandByte.PRT_SET_HEAT_DENSITY)

    def sendFeedLineToBt(self, length):
        """走纸指定行数
        
        Args:
            length: 走纸长度（行数）
        """
        msg = struct.pack('<H', length)
        self.sendToBt(msg, BtCommandByte.PRT_FEED_LINE)

    def queryBatteryStatus(self):
        """查询电池状态"""
        msg = struct.pack('<B', 1)
        self.sendToBt(msg, BtCommandByte.PRT_GET_BAT_STATUS)

    def queryDensity(self):
        """查询当前打印浓度"""
        msg = struct.pack('<B', 1)
        self.sendToBt(msg, BtCommandByte.PRT_GET_HEAT_DENSITY)

    def sendFeedToHeadLineToBt(self, length):
        """走纸到打印头位置
        
        Args:
            length: 走纸长度（行数）
        """
        msg = struct.pack('<H', length)
        self.sendToBt(msg, BtCommandByte.PRT_FEED_TO_HEAD_LINE)

    def queryPowerOffTime(self):
        """查询自动关机时间"""
        msg = struct.pack('<B', 1)
        self.sendToBt(msg, BtCommandByte.PRT_GET_POWER_DOWN_TIME)

    def querySNFromBt(self):
        """查询设备序列号"""
        msg = struct.pack('<B', 1)
        self.sendToBt(msg, BtCommandByte.PRT_GET_SN)

    def queryHardwareInfo(self):
        """查询硬件信息"""
        msg = struct.pack('<B', 1)
        self.sendToBt(msg, BtCommandByte.PRT_GET_HW_INFO)


class PrinterCLI:
    """打印机命令行交互界面
    
    提供交互式的打印机控制界面，支持文本、图片、二维码打印
    """
    def __init__(self, mmj):
        self.mmj = mmj
        self.font_size = 24

    def run(self):
        help_text = self._help_text()
        print(help_text)

        if self.mmj.connected:
            self.mmj.registerCrcKeyToBt()
            self.mmj.sendDensityToBt(100)
            self.mmj.sendPowerOffTimeToBt(0)
            text = ""
            while True:
                self._process_text(text)
                try:
                    text = input("喵喵机2 > ").strip()
                except (EOFError, KeyboardInterrupt):
                    print("\n退出。")
                    break
        else:
            logging.error("Oops! Cannot establish connection with Paperang devices.")

    def _help_text(self):
        return """欢迎使用Paperang2终端打印工具@2025
反馈邮箱：createskyblue@outlook.com
项目地址：https://github.com/createskyblue/miaomiaoji-tool-gen2
感谢：https://github.com/ihciah/miaomiaoji-tool
字体来自：https://github.com/subframe7536/maple-font
项目为MIT协议

支持的指令:
/selftest        - 打印自检页
/fontsize <int>  - 设置字体大小 (默认24)
/qrcode <string> - 生成并打印二维码
/imgmode <mode>  - 设置图像处理模式  floyd(缩写f) 或 adaptive(缩写a)
/help            - 显示此帮助信息

请输入图片路径或文字内容，支持jpg、png、bmp、gif、jpeg格式图片
"""

    def _process_text(self, text):
        """处理用户输入的文本或命令
        
        Args:
            text: 用户输入的文本、命令或图片路径
        """
        global image_process_mode
        if text == "":
            # 空行：走纸25行
            self.mmj.sendFeedLineToBt(25)
        elif text == "/selftest":
            # 打印自检页
            self.mmj.sendSelfTestToBt()
        elif text.startswith("/fontsize "):
            # 设置字体大小
            self._set_fontsize(text)
        elif text.startswith("/imgmode "):
            # 设置图像处理模式
            image_process_mode = self._set_imgmode(text) or image_process_mode
        elif text.startswith("/qrcode "):
            # 生成并打印二维码
            self._print_qrcode(text)
        elif text == "/help":
            # 显示帮助
            print(self._help_text())
            img = TextConverter.text2bmp(self._help_text(), font_size=self.font_size)
            self.mmj.sendImageToBt(img)
        elif os.path.isfile(text) and any(text.lower().endswith(ext) for ext in ['.jpg', '.jpeg', '.png', '.bmp', '.gif']):
            # 打印图片文件
            self._print_image(text)
        elif text:
            # 打印文本
            img = TextConverter.text2bmp(text, font_size=self.font_size)
            self.mmj.sendImageToBt(img)

    def _set_fontsize(self, text):
        """设置字体大小
        
        Args:
            text: 命令字符串（如 "/fontsize 24"）
        """
        try:
            new_font_size = int(text.split(" ")[1])
            if 8 <= new_font_size <= 72:
                self.font_size = new_font_size
                print(f"字体大小已设置为: {self.font_size}")
            else:
                print("字体大小应在8-72之间")
        except (ValueError, IndexError):
            print("无效的字体大小，例如: /fontsize 24")

    def _set_imgmode(self, text):
        """设置图像处理模式
        
        Args:
            text: 命令字符串（如 "/imgmode floyd"）
            
        Returns:
            str: 新的图像处理模式，如果设置失败返回None
        """
        try:
            mode = text.split(" ")[1].lower()
            if mode in ["floyd", "adaptive", "f", "a"]:
                print(f"图像处理模式已设置为: {mode}")
                ImageConverter.current_mode = mode
                return mode
            else:
                print("无效的图像处理模式，请使用 floyd(f) 或 adaptive(a)")
        except IndexError:
            print("请提供图像处理模式，例如: /imgmode f")
        return None

    def _print_qrcode(self, text):
        """生成并打印二维码
        
        Args:
            text: 命令字符串（如 "/qrcode Hello World"）
        """
        try:
            qr_string = text[8:].strip()  # 提取二维码内容
            if qr_string:
                img_data = ImageConverter.generate_qr_code(qr_string)
                self.mmj.sendImageToBt(img_data)
            else:
                print("请提供二维码内容，例如: /qrcode Hello World")
        except Exception as e:
            print(f"二维码生成失败: {e}")

    def _print_image(self, image_path):
        """打印图片文件
        
        Args:
            image_path: 图片文件路径
        """
        try:
            img_data = ImageConverter.process_image_for_printing_with_mode(image_path, image_process_mode)
            self.mmj.sendImageToBt(img_data)
        except Exception as e:
            print(f"图片打印失败: {e}")


def printImg(img_bytes):
    """在终端打印图像预览（调试用）
    
    Args:
        img_bytes: 图像字节数据
    """
    for i in range(0, len(img_bytes)*8):
        print("*" if img_bytes[i//8]>>(7-(i%8))&0x01 == 1 else ".", end="")
        if (i+1)%384==0:
            print("|")


if __name__ == "__main__":
    from config import setup_config
    logging.getLogger().setLevel(logging.INFO)
    cfg = setup_config()
    mmj = BtManager(cfg)
    cli = PrinterCLI(mmj)
    cli.run()
