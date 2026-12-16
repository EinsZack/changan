"""每张照片调用一次；一张输入对应一张输出。"""
import cv2


def process_image(image, params):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    limit = params['threshold']
    mode = cv2.THRESH_BINARY_INV if params['invert'] else cv2.THRESH_BINARY
    _, result = cv2.threshold(gray, limit, 255, mode)
    return result
