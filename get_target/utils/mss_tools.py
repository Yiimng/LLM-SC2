import time
import mss
import mss.tools
import win32gui
import win32con
import win32api

from PIL import Image

HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_SHOWWINDOW = 0x0040

APP_TITLE_KEYWORD = "StarCraft II"  # 窗口标题通常包含这个

def move_mouse_to(x, y):
    """把鼠标移动到屏幕坐标 (x, y)"""
    win32api.SetCursorPos((x, y))
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


def set_topmost(hwnd, topmost=True):
    win32gui.SetWindowPos(
        hwnd,
        HWND_TOPMOST if topmost else HWND_NOTOPMOST,
        0, 0, 0, 0,
        SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW
    )

def _enum_windows():
    wins = []
    def _callback(hwnd, _):
        if win32gui.IsWindowVisible(hwnd):
            title = win32gui.GetWindowText(hwnd)
            if title:
                wins.append((hwnd, title))
    win32gui.EnumWindows(_callback, None)
    return wins

def find_sc2_hwnd(keyword=APP_TITLE_KEYWORD):
    for hwnd, title in _enum_windows():
        if keyword.lower() in title.lower():
            return hwnd
    return None

def bring_to_foreground(hwnd):
    # 将窗口置前（避免被遮挡导致截到其他内容）
    try:
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass

def get_client_bbox(hwnd):
    """
    返回 SC2 客户端区域在屏幕上的 bbox: (left, top, width, height)
    用 ClientToScreen 把客户区左上角转换为屏幕坐标，避免边框/标题栏偏移。
    """
    # 客户区尺寸（相对客户端坐标）
    cl = win32gui.GetClientRect(hwnd)      # (0, 0, w, h)
    pt = win32gui.ClientToScreen(hwnd, (0, 0))  # 客户区左上角的屏幕坐标
    left, top = pt
    width  = cl[2] - cl[0]
    height = cl[3] - cl[1]
    return left, top, width, height

def grab_sc2_frame(save_path=None, screen_map=False, mouse_move=None):
    hwnd = find_sc2_hwnd()
    if not hwnd:
        raise RuntimeError("未找到 SC2 窗口（标题含 'StarCraft II'）。请确认已运行且为窗口化/无边框模式。")

    bring_to_foreground(hwnd)
    left, top, w, h = get_client_bbox(hwnd)

    # 可选：确保窗口不是最小化，且有尺寸
    if w <= 0 or h <= 0:
        raise RuntimeError("SC2 客户区尺寸异常（可能窗口最小化或不可见）。")

    set_topmost(hwnd, True)
    img, img_mini = None, None
    coordinate = None

    if not screen_map:
        with mss.mss() as sct:
            monitor = {"left": left, "top": top, "width": w, "height": h}
            sct_img = sct.grab(monitor)  # 原始 BGRA
            # 转 PIL 图像（会变为 RGB）
            img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")

            if save_path:
                img.save(save_path[0])
            # set_topmost(hwnd, False)
            # return img
        minimap_size = int(h / 4)
        minimap_left = left + 0
        minimap_top = top + (h - minimap_size)
        coordinate = [minimap_left, minimap_top, minimap_size, minimap_size]
        with mss.mss() as sct:
            monitor = {
                "left": minimap_left,
                "top": minimap_top,
                "width": minimap_size,
                "height": minimap_size,
            }
            sct_img = sct.grab(monitor)
            img_mini = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")

            if save_path:
                img_mini.save(save_path[1])

    else:
        if isinstance(mouse_move[0], list):
            for cnt, coord in enumerate(mouse_move):
                move_mouse_to(coord[0], coord[1])
                save_path_i = save_path[0][:-4] + "_" + str(cnt) + ".png"
                with mss.mss() as sct:
                    monitor = {"left": left, "top": top, "width": w, "height": h}
                    sct_img = sct.grab(monitor)  # 原始 BGRA
                    # 转 PIL 图像（会变为 RGB）
                    img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")

                    if save_path:
                        img.save(save_path_i)
        else:
            move_mouse_to(mouse_move[0], mouse_move[1])
            with mss.mss() as sct:
                monitor = {"left": left, "top": top, "width": w, "height": h}
                sct_img = sct.grab(monitor)  # 原始 BGRA
                # 转 PIL 图像（会变为 RGB）
                img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")

                if save_path:
                    img.save(save_path[0])

    set_topmost(hwnd, False)
    return img, img_mini, coordinate



if __name__ == "__main__":
    # 示例：每秒抓一帧，共 5 帧
    for i in range(5):
        img, img_mini = grab_sc2_frame(save_path=f"sc2_frame_{i}.png")
        print(f"saved sc2_frame_{i}.png, size={img.size}")
        time.sleep(1)
