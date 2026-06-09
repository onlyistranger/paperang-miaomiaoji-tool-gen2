#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
喵喵机2 命令行打印工具

提供命令行接口，支持文本打印、图像打印、二维码生成、配置管理等功能
使用argparse实现子命令模式，便于扩展和使用
"""

import argparse
import os
import sys
import logging

from config import setup_config
from message_process import BtManager
from image_process import TextConverter, ImageConverter


def init_printer():
    """初始化打印机连接
    
    加载配置、建立连接、设置打印参数
    
    Returns:
        BtManager: 初始化完成的打印机管理器实例
        
    Raises:
        SystemExit: 如果连接失败则退出程序
    """
    cfg = setup_config()
    mmj = BtManager(cfg)
    if not mmj.connected:
        print("打印机连接失败，请检查串口配置与设备连接。", file=sys.stderr)
        sys.exit(1)
    # 初始化打印参数
    mmj.registerCrcKeyToBt()      # 注册CRC密钥
    mmj.sendDensityToBt(100)      # 设置打印浓度为100
    mmj.sendPowerOffTimeToBt(0)   # 禁用自动关机
    return mmj


def _decode_escapes(s):
    """解码转义字符
    
    处理文本中的转义序列（如\\n, \\t等）
    
    Args:
        s: 包含转义字符的字符串
        
    Returns:
        str: 解码后的字符串
    """
    return s.replace('\\n', '\n').replace('\\t', '\t').replace('\\r', '\r').replace('\\\\', '\\')


def cmd_text(args):
    """命令：打印文本
    
    Args:
        args: 命令行参数对象，包含text、font_size、feed等属性
    """
    mmj = init_printer()
    text = _decode_escapes(args.text)  # 解码转义字符
    img = TextConverter.text2bmp(text, font_size=args.font_size)
    mmj.sendImageToBt(img)
    if args.feed:
        mmj.sendFeedLineToBt(args.feed)  # 打印后走纸
    mmj.disconnect()


def cmd_image(args):
    """命令：打印图片
    
    Args:
        args: 命令行参数对象，包含path、mode、feed等属性
    """
    mmj = init_printer()
    if not os.path.isfile(args.path):
        print(f"文件不存在: {args.path}", file=sys.stderr)
        sys.exit(1)
    img_data = ImageConverter.process_image_for_printing_with_mode(args.path, args.mode)
    mmj.sendImageToBt(img_data)
    if args.feed:
        mmj.sendFeedLineToBt(args.feed)
    mmj.disconnect()


def cmd_qrcode(args):
    """命令：打印二维码
    
    Args:
        args: 命令行参数对象，包含text、feed等属性
    """
    mmj = init_printer()
    img_data = ImageConverter.generate_qr_code(args.text)
    mmj.sendImageToBt(img_data)
    if args.feed:
        mmj.sendFeedLineToBt(args.feed)
    mmj.disconnect()


def cmd_selftest(args):
    """命令：打印自检页
    
    Args:
        args: 命令行参数对象
    """
    mmj = init_printer()
    mmj.sendSelfTestToBt()
    mmj.disconnect()


def cmd_feed(args):
    """命令：走纸
    
    Args:
        args: 命令行参数对象，包含length属性
    """
    mmj = init_printer()
    mmj.sendFeedLineToBt(args.length)
    mmj.disconnect()


def cmd_config(args):
    """命令：配置管理
    
    查看当前配置、列出可用串口或设置串口
    
    Args:
        args: 命令行参数对象，包含list、set_port等属性
    """
    from config import load_config, list_serial_ports, save_config
    cfg = load_config()
    if args.set_port:
        cfg["serial_port"] = args.set_port
        save_config(cfg)
        print(f"已设置串口: {args.set_port}")
        return
    if args.list:
        ports = list_serial_ports()
        print("当前可用串口:")
        for device, desc in ports:
            marker = " *" if device == cfg.get("serial_port") else ""
            print(f"  {device} - {desc}{marker}")
        return
    print(f"当前配置: {cfg}")


def main():
    """命令行主入口函数
    
    解析命令行参数并调用相应的处理函数
    """
    # 创建主命令解析器
    parser = argparse.ArgumentParser(
        prog="paperang_cli",
        description="喵喵机2 Paperang 命令行打印工具"
    )
    subparsers = parser.add_subparsers(dest="command")

    # text 子命令：打印文本
    p_text = subparsers.add_parser("text", help="打印文字")
    p_text.add_argument("text", help="要打印的文字内容")
    p_text.add_argument("--font-size", type=int, default=24, help="字体大小 (默认24)")
    p_text.add_argument("--feed", type=int, default=250, help="打印后走纸长度 (默认250)")
    p_text.set_defaults(func=cmd_text)

    # image 子命令：打印图片
    p_img = subparsers.add_parser("image", help="打印图片")
    p_img.add_argument("path", help="图片路径")
    p_img.add_argument("--mode", choices=["floyd", "adaptive", "f", "a"], default="floyd",
                       help="图像处理模式：floyd(Floyd-Steinberg抖动) 或 adaptive(自适应阈值), 默认floyd")
    p_img.add_argument("--feed", type=int, default=250, help="打印后走纸长度 (默认250)")
    p_img.set_defaults(func=cmd_image)

    # qrcode 子命令：生成并打印二维码
    p_qr = subparsers.add_parser("qrcode", help="打印二维码")
    p_qr.add_argument("text", help="二维码内容")
    p_qr.add_argument("--feed", type=int, default=250, help="打印后走纸长度 (默认250)")
    p_qr.set_defaults(func=cmd_qrcode)

    # selftest 子命令：打印自检页
    p_test = subparsers.add_parser("selftest", help="打印自检页")
    p_test.set_defaults(func=cmd_selftest)

    # feed 子命令：走纸
    p_feed = subparsers.add_parser("feed", help="走纸")
    p_feed.add_argument("length", type=int, help="走纸长度（单位：像素行）")
    p_feed.set_defaults(func=cmd_feed)

    # config 子命令：配置管理
    p_cfg = subparsers.add_parser("config", help="查看或修改配置")
    p_cfg.add_argument("--list", action="store_true", help="列出所有可用串口设备")
    p_cfg.add_argument("--set-port", help="设置要使用的串口，例如 COM10 (Windows) 或 /dev/ttyUSB0 (Linux)")
    p_cfg.set_defaults(func=cmd_config)

    # 解析命令行参数
    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    # 设置日志级别
    logging.getLogger().setLevel(logging.INFO)
    # 执行相应的命令处理函数
    args.func(args)


if __name__ == "__main__":
    main()
