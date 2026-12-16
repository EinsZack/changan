# 假设这是你原来写好的程序。它不需要知道平台的存在。
import cv2


def brighten(photo, amount):
    return cv2.addWeighted(photo, 1, photo, 0, amount)
