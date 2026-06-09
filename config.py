"""
配置管理模块
用于管理喵喵机串口连接配置，包括串口选择、波特率等参数
"""
import json
import os
import serial.tools.list_ports

# 配置文件路径（与脚本在同一目录）
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

# 默认配置参数
DEFAULT_CONFIG = {
    "serial_port": None,      # 串口名称（如COM10），None表示未配置
    "baudrate": 115200,       # 波特率：115200
    "timeout": 1              # 超时时间：1秒
}


def load_config():
    """加载配置文件
    
    从config.json读取配置，如果文件不存在则返回默认配置
    
    Returns:
        dict: 配置字典，包含serial_port、baudrate、timeout等键
    """
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        return {**DEFAULT_CONFIG, **cfg}  # 合并默认配置和用户配置
    return DEFAULT_CONFIG.copy()


def save_config(cfg):
    """保存配置到文件
    
    Args:
        cfg: 配置字典
    """
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def list_serial_ports():
    """列出系统中所有可用的串口
    
    Returns:
        list: [(设备名, 描述), ...] 元组列表
    """
    ports = serial.tools.list_ports.comports()
    return [(p.device, f"{p.description}") for p in ports]


def setup_config():
    """设置配置（交互式）
    
    首次运行时引导用户选择串口并保存配置
    如果配置已存在则直接返回
    
    Returns:
        dict: 配置字典
        
    Raises:
        RuntimeError: 如果没有可用的串口设备
    """
    cfg = load_config()
    if cfg.get("serial_port"):
        return cfg

    print("首次启动，未找到串口配置。")
    ports = list_serial_ports()
    if not ports:
        print("未检测到可用串口，请检查设备连接后重试。")
        raise RuntimeError("No serial ports available")

    print("\n可用串口列表：")
    for idx, (device, desc) in enumerate(ports, 1):
        print(f"  {idx}. {device} - {desc}")

    # 循环提示用户选择，直到输入有效
    while True:
        try:
            choice = int(input("\n请选择串口编号: ").strip())
            if 1 <= choice <= len(ports):
                selected = ports[choice - 1][0]
                break
            else:
                print("输入无效，请重新选择。")
        except ValueError:
            print("请输入数字编号。")

    # 保存用户选择的串口配置
    cfg["serial_port"] = selected
    save_config(cfg)
    print(f"已保存配置: {selected} -> {CONFIG_FILE}\n")
    return cfg
