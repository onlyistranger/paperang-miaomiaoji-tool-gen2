"""
图像处理模块
提供文本转图像、图像处理、二值化、二维码生成等功能
"""
from PIL import Image, ImageDraw, ImageFont
import numpy as np
import qrcode

class ImageConverter:
    """图像转换器类
    
    负责图像预处理、二值化、二维码生成等功能
    将各种格式的图像转换为打印机可识别的二进制位图数据
    """
    
    # 默认图像处理模式
    current_mode = "auto"
    
    def pre_process(im):
        """图像预处理：缩放到固定宽度
        
        Args:
            im: PIL图像对象
            
        Returns:
            Image: 处理后的灰度图像（宽度576）
        """
        fixed_width = 576  # 打印机固定宽度
        # 转换为灰度图
        if im.mode != 'L':
            gray = im.convert('L')
        else:
            gray = im
        # 按比例缩放到固定宽度
        ratio = float(fixed_width) / gray.width
        new_height = int(gray.height * ratio)
        new_im = gray.resize((fixed_width, new_height), Image.LANCZOS)
        return new_im

    def frombits(bitmap):
        """从位图数组生成字节数据
        
        Args:
            bitmap: 位列表（每个元素为0或1）
            
        Returns:
            bytes: 字节数据
        """
        data = b''
        # 每8个bit合成一个字节
        for b in range(0, len(bitmap), 8):
            data += bytes([int(''.join([str(bitmap[i]) for i in range(b, b + 8)]), 2)])
        return data

    def im2bmp(im):
        """将PIL图像转换为打印机二进制位图格式
        
        Args:
            im: PIL图像对象
            
        Returns:
            bytes: 二进制位图数据（每8个像素打包成1字节）
        """
        # 转换为二值图像（黑白）
        im_binary = im.point(lambda x: 0 if x < 128 else 255, mode='1')
        
        # 转换为numpy数组便于处理
        img_array = np.array(im_binary)
        height, width = img_array.shape
        
        # 将像素位打包成字节
        ret = b''
        byte_data = 0
        
        # 逐行处理图像数据
        for y in range(height):
            for x in range(width):
                byte_data <<= 1
                # 反转：白色为0，黑色为1
                byte_data |= 0 if img_array[y, x] else 1
                if (y * width + x + 1) % 8 == 0:
                    ret += bytes([byte_data])
                    byte_data = 0

        return ret
    
    def floyd_steinberg_dithering(im):
        """Floyd-Steinberg扩散抖动算法
        
        将灰度图像转换为高质量的二值图像，通过误差扩散保留更多细节
        适合照片等连续色调图像
        
        Args:
            im: PIL灰度图像对象
            
        Returns:
            Image: 扩散处理后的灰度图像
        """
        
        # 转换为numpy数组进行处理
        img_array = np.array(im, dtype=np.float32)
        height, width = img_array.shape
        
        # Floyd-Steinberg扩散算法
        for y in range(height):
            for x in range(width):
                old_pixel = img_array[y, x]
                new_pixel = 255 if old_pixel > 128 else 0
                img_array[y, x] = new_pixel
                quant_error = old_pixel - new_pixel
                
                # 扩散误差到相邻像素
                if x + 1 < width:
                    img_array[y, x + 1] += quant_error * 7 / 16
                
                if y + 1 < height:
                    if x - 1 >= 0:
                        img_array[y + 1, x - 1] += quant_error * 3 / 16
                    img_array[y + 1, x] += quant_error * 5 / 16
                    if x + 1 < width:
                        img_array[y + 1, x + 1] += quant_error * 1 / 16
        
        # 转换回PIL图像
        # 限制像素值范围在0-255之间
        img_array = np.clip(img_array, 0, 255)
        result_img = Image.fromarray(img_array.astype(np.uint8), mode='L')
        return result_img

    def adaptive_threshold(im):
        """自适应阈值二值化算法
        
        使用局部自适应阈值进行二值化，适合文档等对比度不均匀的图像
        
        Args:
            im: PIL灰度图像对象
            
        Returns:
            Image: 自适应二值化后的图像
        """
        # 转换为numpy数组
        img_array = np.array(im)
        
        # 使用局部自适应阈值处理
        window_size = 15  # 局部窗口大小
        half_window = window_size // 2
        
        # 添加边界填充
        padded_img = np.pad(img_array, ((half_window, half_window), (half_window, half_window)), mode='reflect')
        
        # 初始化输出数组
        output = np.zeros_like(img_array)
        height, width = img_array.shape
        
        # 对每个像素计算局部阈值
        for y in range(height):
            for x in range(width):
                # 获取局部区域
                local_region = padded_img[y:y+window_size, x:x+window_size]
                # 计算局部均值
                local_mean = np.mean(local_region)
                # 阈值为局部均值减去常数（增强对比度）
                threshold = local_mean - 5
                # 应用阈值
                output[y, x] = 0 if img_array[y, x] < threshold else 255
                
        return Image.fromarray(output.astype(np.uint8), mode='L')

    def count_black_pixels(im):
        """计算图像中黑色像素的数量
        
        Args:
            im: PIL图像对象
            
        Returns:
            int: 黑色像素数量
        """
        # 转换为二值图像
        binary_img = im.point(lambda x: 0 if x < 128 else 255, mode='1')
        # 转换为numpy数组并计数
        img_array = np.array(binary_img)
        return np.sum(img_array == 0)  # 统计黑色像素(0)的数量

    def process_image_for_printing_with_mode(image_path, mode="auto"):
        """根据指定模式处理图像以适应打印
        
        完整的图像处理流程：旋转、缩放、二值化、编码
        
        Args:
            image_path: 图像文件路径
            mode: 图像处理模式
                  - "floyd" 或 "f": Floyd-Steinberg扩散
                  - "adaptive" 或 "a": 自适应阈值
                  
        Returns:
            bytes: 处理后的二进制打印数据
        """
        # 打开图像
        original_img = Image.open(image_path)
        
        # 自动旋转：选择最适合打印的方向
        # 打印机宽度固定为576像素
        width, height = original_img.size
        ratio_original = float(width) / height
        ratio_rotated = float(height) / width
        
        # 判断是否需要旋转
        # 如果旋转后的宽高比更适合打印（更接近横向），则旋转
        if ratio_rotated < ratio_original and ratio_original > 1.2 and ratio_original < 2:
            # 旋转90度以获得更好的打印效果
            original_img = original_img.rotate(-90, expand=True)
            
        # 只有当图像宽度大于576时才缩小，否则居中处理
        if original_img.width > 576:
            resized_img = original_img.resize((576, int(original_img.height * 576 / original_img.width)), Image.LANCZOS)
            # 转换为灰度图
            resized_img = resized_img.convert('L')
        else:
            # 宽度小于576时需要在白色背景上居中
            resized_img = Image.new("L", (576, original_img.height), 255)  # 白色背景
            paste_x = (576 - original_img.width) // 2
            resized_img.paste(original_img, (paste_x, 0))
        
        # 根据模式选择二值化算法
        if mode == "floyd" or mode == "f":
            # 使用Floyd-Steinberg扩散算法（推荐用于照片）
            processed_img = ImageConverter.floyd_steinberg_dithering(resized_img)
        elif mode == "adaptive" or mode == "a":
            # 使用自适应二值化算法（推荐用于文档）
            processed_img = ImageConverter.adaptive_threshold(resized_img)
        
        # 转换为打印机可识别的位图数据格式
        bmp_data = ImageConverter.im2bmp(processed_img)
        
        return bmp_data

    def process_image_for_printing(image_path):
        """处理图像以适应打印（兼容接口）
        
        为保持向后兼容而保留的接口，默认使用auto模式
        
        Args:
            image_path: 图像文件路径
            
        Returns:
            bytes: 处理后的二进制打印数据
        """
        return ImageConverter.process_image_for_printing_with_mode(image_path, "auto")

    def generate_qr_code(qr_string):
        """生成二维码并转换为打印数据
        
        Args:
            qr_string: 二维码内容字符串
            
        Returns:
            bytes: 处理后的二进制打印数据
            
        Raises:
            ValueError: 如果二维码宽度超过576像素
        """
        
        :param qr_string: 二维码内容字符串
        :return: 处理后的二进制打印数据
        """
        # 生成二维码
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=4,
            border=4,
        )
        qr.add_data(qr_string)
        qr.make(fit=True)
        qr_img = qr.make_image(fill_color="black", back_color="white")
        
        # 转换为二值图像
        qr_img = qr_img.convert('1')
        
        # 如果输出的图像宽度不是576，如果小于576，生成一张宽度为576的空白图像然后把二维码放在中间
        qr_width, qr_height = qr_img.size
        if qr_width > 576:
            raise ValueError("二维码太大无法打印")
        elif qr_width != 576:
            # 创建宽度为576的空白图像并将二维码居中
            new_img = Image.new("1", (576, qr_height), 255)  # 白色背景
            paste_x = (576 - qr_width) // 2
            new_img.paste(qr_img, (paste_x, 0))
            img_data = ImageConverter.im2bmp(new_img)
        else:
            img_data = ImageConverter.im2bmp(qr_img)
            
        return img_data

class TextConverter:
    def text2bmp(text, font_size=24):
        # Use a monospace font
        mono_font_candidates = [
            "MapleMono-NF-CN-Light.ttf"
        ]
        
        font = ImageFont.load_default()
        for font_file in mono_font_candidates:
            try:
                font = ImageFont.truetype(font_file, font_size)
                font.set_variation_by_name("WIDTH")
                break
            except:
                continue
        
        # Split text into lines
        lines = []
        for paragraph in text.split('\n'):
            line = ''
            for char in paragraph:
                # Check the width of the line with the new character
                test_line = line + char
                bbox = font.getbbox(test_line)
                if bbox[2] <= 576:
                    line = test_line
                else:
                    # Line is full, start a new line
                    lines.append(line)
                    line = char
            
            # Add the last line if it's not empty
            if line:
                lines.append(line)
        
        # Calculate line height
        line_height = font.getbbox('A')[3]
        
        # Create a blank image with width 576 (printer width) and height based on number of lines
        img = Image.new('L', (576, line_height * len(lines) + 10), 255)  # White background
        draw = ImageDraw.Draw(img)
        
        # Draw text line by line
        y_text = 0
        for line in lines:
            draw.text((0, y_text), line, font=font, fill=0)  # Black text
            y_text += line_height
        
        return ImageConverter.im2bmp(img)