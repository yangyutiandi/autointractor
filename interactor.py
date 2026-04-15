import datetime
import hashlib
import html
import itertools
import json
import logging
import os
import random
import sqlite3
import time
from functools import partial

print("before trans")
import translators
print("after trans")

import timeout
import re

def is_english_text(s):
    # 允许字母、空格、常见标点（可根据需要调整）
    return bool(re.match(r'^[A-Za-z\s.,!?\'\";:-]+$', s))

# pm list packages -3 | cut -d':' -f2 | tr '\r' ' ' | grep -v com.github.shadowsocks
# 1- adb reboot recovery
# 2- twrp wipe system ; twrp wipe dalvik ; twrp wipe data ; twrp wipe cache ; rm -rf /sdcard/*
# 3- adb push TWRP /sdcard/
# 4- twrp restore clean
# 5- rm -rf /sdcard/TWRP
# adb shell dumpsys window | grep com.android.vending
# adb shell dumpsys activity activities | grep mResumedActivity

# pm list packages -3 | cut -c9- | grep -Ev "(com.github.shadowsocks|org.proxydroid|com.fakemygps.android|org.meowcat.edxposed.manager|edu.berkeley.icsi.haystack|com.topjohnwu.magisk|app.greyshirts.sslcapture|tw.fatminmin.xposed.minminguard|com.cofface.ivader)" | xargs pm uninstall


last_clicked = ""

def dictionary(text):
    en = text
    if not is_english_text(en):
        con = sqlite3.connect('dict.db')
        cur = con.cursor()
        cur.execute(
            '''CREATE TABLE IF NOT EXISTS words (ID INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, original text, en text)''')
        cur.execute("select en from words where original = ?", (text,))
        row = cur.fetchone()

        if row == None:
            i = 0
            while i < 10:
                try:
                    with timeout.timeout(seconds=10):
                        en = translators.translate_text(text)
                        en = html.unescape(en)  #一些字符需要转义
                    break
                except Exception as e:
                    i += 1
                    logging.warning(f"dict error: {e}")
                    time.sleep(2)
                    continue
            logging.debug(f"dict {text} -> {en}")
            cur.execute("insert into words values (?,?,?)",
                        (None, text, en))
            con.commit()
        else:
            en = row[0]
        con.close()
    return en


def view_contains(item, v): #检查item是否包含v
    ibounds = item.getBounds()
    vbounds = v.getBounds()
    if ibounds[0][0] <= vbounds[0][0] and ibounds[0][1] <= vbounds[0][1] and  ibounds[1][0] >= vbounds[1][0] and ibounds[1][1] >= vbounds[1][1]:
        return True
    return False

def simple_clickable(view):
    return view.__getattr__('isEnabled')() and (view.isClickable() and not view.__getattr__('checkable')() )

def check_clickable(view, loose):
    if loose:
        return view.__getattr__('isEnabled')()
    if view.__getattr__('isEnabled')() and ( (view.isClickable() and not view.__getattr__('checkable')() ) or (view.__getattr__('checkable')() and not view.__getattr__('isChecked')()) ):
        return True
    fa = view.getParent()
    if fa is not None and simple_clickable(fa) and view_contains(fa, view):     #若father可被点击且其本身被father包含，那么也可以尝试点击
        return True
    return False


def find_clickable_enable(view, text="", click=False, translate=True, exclude=["None"], obj_class=["android.widget.checkedtextview", "android.view.view", "android.widget.button", "android.widget.textview","android.widget.linearlayout"], attr="text", loose = False):
    if check_clickable(view, loose) and view.getClass().lower() in obj_class:
        if attr.lower() == "text":
            # obj_text = (view.getText()).lower()
            obj_text = dictionary(view.getText()).lower(
            ) if translate else view.getText().lower()
        elif attr.lower() == "id":
            obj_text = view.getId().lower()
            if "/" in obj_text:
                obj_text = obj_text.split("/")[1]
        elif attr.lower() in ("cd","content-desc"):
            # obj_text = (view.getContentDescription()).lower()
            obj_text = dictionary(view.getContentDescription()).lower(
            ) if translate else view.getContentDescription().lower()
        else:
            return None
        text = text.lower()
        if (text == obj_text and exclude == ['None']) or (text in obj_text and len(obj_text) < 64 and (not any(substring in obj_text for substring in exclude) and exclude != ['None'])):
            if click:
                logging.debug("::"+text)
                view.touch()
                global last_clicked
                last_clicked = get_item_degist(view)
            return True

def find_scrollable(view, obj_class):
    if view.isScrollable() and view.getClass().lower() in obj_class:
        return True
    return False

def check_view_needed(v, node_list):
    magics = ["view", "hide", "show", "clear", "clean", "del", "empty", "icon", "img"]  # 点击输入框后的小标志
    vid = v.getId()
    if not vid:     #TODO: 是否应该将没有vid的也算上？
        return False
    if not check_clickable(v, False):  # 滚动屏幕上的无关紧要的也忽略
        for item in node_list:
            if item.isScrollable() and  view_contains(item, v):
                return False
        pa = v.getParent()      #兄弟节点是scroll的
        if pa is not None:
            for ch in pa.children:
                if ch.isScrollable():
                    return False

    for magic in magics:
        if magic in vid:
            bounds = v.getBounds()
            length = bounds[1][0] - bounds[0][0]
            height = bounds[1][1] - bounds[0][1]
            if length <= 80 and height <= 80:  #TODO:现在是检查图标是否很小，小的话先忽略
                return False
    return True

def agree_something(root):
    # print(f"{root.getId()} in agree", flush=True)
    #TODO:容易引入循环，谨慎
    obj_text = root.getId().lower()
    class_text = root.getClass().lower()
    magics = ["agree", "confirm", "positive", "next"]
    for text in magics:
        # print(f"{root.getId()} check {text} 0", flush=True)
        if text == obj_text or text in obj_text:
            # print(f"{root.getId()} check {text} 1", flush=True)
            if "check" in class_text or "button" in class_text:
                # print(f"{root.getId()} check {text} 2", flush=True)
                # print(obj_text, text, text == obj_text or text in obj_text, flush=True)
                return True
            return True #TODO:造成谁的循环？
    #         print(f"{root.getId()} check {text} 3", flush=True)
    #     print(str(root.getId()), "check", str(text) , "4", flush=True)
    # print(f"{root.getId()} after agree", flush=True)
    return False

def window_hash(root, info_dict = None): #window hash，同时跳过一些无关紧要的组建，防止干扰
    node_list = finder(root, lambda v: True)
    id_list = []
    for v in finder(root, lambda v: True if v.getId() else False):
        if check_view_needed(v, node_list):
            #TODO:可能有错位的问题，不知道什么回事
            id_list.append(str(v.getBounds()) + v.getId())      #仅是用Id可能有重复
    # id_list = [v.getId()
    #            for v in finder(root, lambda v: True if v.getId() else False)]
    id_list.sort()
    res = hashlib.sha256(json.dumps(id_list).encode('utf-8')).hexdigest()
    if info_dict is not None:
        info_dict[res] = (id_list, node_list)
    return res


def show_dbg(memory, info_dict):
    res = "\n"
    for key, item in memory.items():
        res += f"{key}\n"
        dbgnode = info_dict[key]
        res += f"\t{str(item)}\n"
        res += "\t"+'; '.join(map(str, dbgnode[0])) + '\n'
        # res += "\t"+ '\n\t'.join(map(str, dbgnode[1])) + '\n'
    return res

def problem(view):
    if view.getText().startswith("Can't download"):
        # "You're offline"
        return True
    return False

def get_item_degist(node):
    # 我们不使用node.getUniqueId()，因为再次回到这个界面后，dump出的getUniqueId()可能是不同的
    return str(node.getBounds()) + node.getId() + str(node.isClickable()) + str(node.__getattr__('isEnabled')())

def is_last_clicked(node):
    return get_item_degist(node) == last_clicked

def finder(root, transform=str, nlist=None, count=None, window_hash="", memory=None):
    if count is None:
        count = [-1]
    if memory is None:
        memory = dict()
    if nlist is None:
        nlist = []
    if not root or count[0] == 0:
        return
    if memory.get(window_hash) is not None and get_item_degist(root) in memory.get(window_hash):
        # TODO: 这里使用memory防止重复点击，但是有些界面会重复出现，现在考虑一些内容可以被二次点击
        if ((root.__getattr__('checkable')() and not root.__getattr__('isChecked')()) or agree_something(root)) and not is_last_clicked(root):     # checkable,可以打上勾 #同意按钮也可以再次点击
            # print(root.getId(), root.__getattr__('checkable')() , root.__getattr__('isChecked')() , agree_something(root))
            pass
        else:
            return

    # if transform(root) and (window_hash == "" or memory.get(window_hash) == None or get_item_degist(root) not in memory.get(window_hash)):
    if transform(root):
        if count[0] != -1:
            count[0] -= 1
        nlist.append(root)
        if window_hash != "":
            if window_hash in memory:
                memory.get(window_hash).add(get_item_degist(root))
            else:
                memory.update({window_hash: {get_item_degist(root)}})

    for ch in root.children:
        finder(ch, transform=transform, nlist=nlist, count=count,
               window_hash=window_hash, memory=memory)
    return nlist


def get_root(device, window=-1, sleep=0.5):
    device.close_keyboard()
    for chance in range(0, 10):
        try:
            list = device.vc.dump(window=window, sleep=sleep)
            for n in list:
                if n.getParent() is None:
                    return n
        except Exception as e:
            if chance < 3:
                time.sleep(2)
                continue
            raise e
    return None


class GooglePlay():
    def __init__(self, device):
        self.device = device

    def install(self, package):
        self.device.close_app("com.android.vending")
        self.device.wait_if_internet_isnt_available()
        self.open_package_page(package)
        # time.sleep(3)
        name = self.get_package_name()
        root = get_root(self.device)
        if None in (self.is_package_installable(package), self.get_package_name()) and finder(root, transform=partial(
                find_clickable_enable, text="Understood", click=True, translate=False)) == []:
            logging.debug(str(name) + " " + package)
            return None
        try:
            with timeout.timeout(seconds=200):
                uninstallable = 0
                while True:
                    if os.path.exists("./skip"):
                        os.remove("./skip")
                        return None
                    # self.device.close_app("com.android.chrome")
                    # self.device.close_app("org.lineageos.jelly")
                    logging.debug("4444")
                    self.device.wait_if_internet_isnt_available()
                    self.device.d.wake()
                    # time.sleep(2)
                    root = get_root(self.device)
                    if self.is_gp_open(root=root) == False or name != self.get_package_name():
                        self.open_package_page(package)

                    if finder(root, transform=partial(
                            find_clickable_enable, text="Open", translate=False)) or finder(root, transform=partial(
                            find_clickable_enable, text="Enable", translate=False)):
                        return True

                    if finder(root, transform=partial(
                            find_clickable_enable, text="Play", translate=False)):
                        return True

                    if finder(root, transform=partial(
                            find_clickable_enable, text="Uninstall", translate=False)):
                        if uninstallable >= 2:
                            return None
                        uninstallable += 1
                        continue

                    if finder(root, transform=partial(
                            find_clickable_enable, text="Install", click=True, translate=False)) or finder(root, transform=partial(
                            find_clickable_enable, text="Try again", click=True, translate=False)) or finder(root, transform=partial(
                            find_clickable_enable, text="Retry", click=True, translate=False)) or finder(root, transform=partial(
                            find_clickable_enable, text="Accept", click=True, translate=False)) or finder(root, transform=partial(
                            find_clickable_enable, text="Update", click=True, translate=False)) or finder(root, transform=partial(
                            find_clickable_enable, text="Skip", click=True, translate=False)) or finder(root, transform=partial(
                            find_clickable_enable, text="Accept", click=True, translate=False)) or finder(root, transform=partial(
                            find_clickable_enable, text="No thanks", click=True, translate=False)) or finder(root, transform=partial(
                            find_clickable_enable, text="Continue", click=True, translate=False)) or finder(root, transform=partial(
                            find_clickable_enable, text="Ok", click=True, translate=False)):
                        logging.debug("5555")
                        continue
                    if finder(root, transform=partial(
                            find_clickable_enable, text="Got it", click=True, translate=False)) or finder(root, transform=partial(
                            find_clickable_enable, text="Understood", click=True, translate=False)):
                        return None
        except:
            # return None
            self.device.d.wake()
            root = get_root(self.device)
            if self.is_gp_open(root=root) == False or name != self.get_package_name():
                self.open_package_page(package)
            if finder(root, transform=partial(find_clickable_enable, text="Cancel", click=True, translate=False)) or finder(root, transform=partial(find_clickable_enable, text="Uninstall", click=True, translate=False)):
                return None
            else:
                time.sleep(2)
                self.device.uninstall_app(package)
                return None

    def is_package_installable(self, package):
        if self.is_gp_open():
            items = [c.getText() for i in self.device.vc.dump() if i.getClass() == "android.view.ViewGroup" and i.getParent(
            ).getClass() != "android.widget.LinearLayout" for c in i.getChildren()]
            if "Install" in items or "Update" in items or "Open" in items:
                return True

    def is_gp_open(self, root='root'):
        if root == 'root':
            root = get_root(self.device)
            # google loading page hash
            while window_hash(root) == "bcdec05b796550fb1c36544f80af3d15dec9c4d4bcede57fe9187ab65ce632be":
                root = get_root(self.device)
        current_activity = self.device.get_current_activity()
        if current_activity and current_activity.startswith("com.android.vending") and (not finder(root, transform=problem)):
            return True
        return False

    def get_package_name(self):
        if self.is_gp_open():
            _try = 0
            while _try < 2:
                while True:
                    root = get_root(self.device)
                    if (finder(root, transform=partial(
                            find_clickable_enable, text="Retry", click=True, translate=False)) or finder(root, transform=partial(
                            find_clickable_enable, text="Understood", click=True, translate=False)) or finder(root, transform=partial(
                            find_clickable_enable, text="Skip", click=True, translate=False)) or finder(root, transform=partial(
                            find_clickable_enable, text="Accept", click=True, translate=False)) or finder(root, transform=partial(
                            find_clickable_enable, text="No, thanks", click=True, translate=False)) or finder(root, transform=partial(
                            find_clickable_enable, text="Continue", click=True, translate=False)) or finder(root, transform=partial(
                            find_clickable_enable, text="Got it", click=True, translate=False))) == []:
                        logging.debug("7777")
                        break
                try:
                    return [i.getText() for i in self.device.vc.dump() if i.getClass() == "android.widget.TextView" and i.getParent().getClass() == "android.widget.LinearLayout"][0]
                except:
                    _try += 1
                    self.device.d.shell('input keyevent KEYCODE_BACK')
            # if not re.match(r'^(2[0-3]|[01]?[0-9]):([0-5]?[0-9])$', name):
        return None


    def open_package_page(self, package):
        self.device.d.wake()
        self.device.shell(
            "am start -a android.intent.action.VIEW -d 'market://details?id=" + package + "'")
        for _ in range(0, 5):
            time.sleep(0.5)
            if self.is_gp_open() == True:
                return True
        return False

def parse_params(params):
    res = dict()
    for cat, val in params.items():
        nd = dict()
        for key, value in val.items():

            if ' ' in key:
                nd[key.replace(' ', '')] = value if type(value) is not list else list(w.replace(' ', '')
                                                                                      if ' ' in w else w for w in value)
                nd[key.replace(' ', '-')] = value if type(value) is not list else list(w.replace(' ', '-')
                                                                                       if ' ' in w else w for w in
                                                                                       value)
                nd[key.replace(' ', '_')] = value if type(value) is not list else list(w.replace(' ', '_')
                                                                                       if ' ' in w else w for w in
                                                                                       value)
            else:
                nd[key] = value if type(value) is not list else list(
                    itertools.chain.from_iterable([w.replace(' ', ''), w.replace(
                        ' ', '_'), w.replace(' ', '-')] if ' ' in w else [w] for w in value))
        res[cat] = nd
    return res

class App:
    def __init__(self, device, package, stage, analysis_time, param_path="./interactor_parameters.json"):
        self.d = device
        self.p = package
        self.t = analysis_time
        self.stage = str(stage)
        self.memory = dict()
        self.debug_hash = dict()
        with open(param_path, 'r') as file:
            self.params = json.loads(file.read())
        self.param_dict = parse_params(self.params)

    def get_params(self, text=True):
        if text:
            return self.params
        else:
            return self.param_dict

    def find_and_click_by_text(self, root, obj_class, loose = False):
        w_hash = window_hash(root, self.debug_hash)
        # print("----------")
        current_activity = self.d.get_current_activity()
        if current_activity in ["com.google.android.gms/.signin.activity.ConsentActivity", "com.google.android.gms/.auth.uiflows.consent.BrowserConsentActivity"]:
            if len(finder(root, transform=partial(find_clickable_enable, text="allow", click=True)) + finder(root, transform=partial(find_clickable_enable, text="continue", click=True))) == 0:
                w = self.d.d.display['width']
                h = self.d.d.display['height']
                s = (w / 2, (h / 3) * 2)
                e = (w / 2, (h / 3))
                self.d.d.drag(s, e, 500, 20, -1)
                self.d.d.drag(s, e, 500, 20, -1)
                # google found
                return True
            # time.sleep(1)
        elif current_activity in ["com.android.vending/com.google.android.finsky.activities.MarketDeepLinkHandlerActivity", "com.android.vending/com.google.android.finsky.billing.acquire.LockToPortraitUiBuilderHostActivity", "com.android.vending/com.google.android.finsky.billing.acquire.SheetUiBuilderHostActivity"] or current_activity.endswith("/com.google.android.gms.ads.AdActivity") or current_activity.endswith("/com.unity3d.services.ads.adunit.AdUnitActivity") or current_activity.endswith("/com.unity3d.ads.adunit.AdUnitActivity"):
            time.sleep(1.5)
            # com.android.vending/com.google.android.finsky.billing.acquire.SheetUiBuilderHostActivity
            print("////////////////")
            self.d.shell('input keyevent KEYCODE_BACK')
            return True
        #TODO: 等待login
        global last_clicked
        for include, exclude in self.get_params()["keywords"].items():
            if not loose and include in ["navigate", "back", "navigate", "cancel", "done"]:         #TODO:先不过早退出？等进入宽松模式后再跳出？
                continue
            if not loose and include in ["outlook", "office365", "outlook", "hotmail", "icloud", "yandex", "gmail.com", "google", "yahoo"]:         #TODO:先不点击诸多提供商
                continue
            for node in finder(root, transform=partial(
                    find_clickable_enable, text=include, exclude=exclude, obj_class=obj_class, attr="CD", loose = loose), count=[1], window_hash=w_hash, memory=self.memory):
                logging.info(f"Click touch CD: {node.getContentDescription()}, text: {node.getText()}, Id: {node.getId()}, key: {include}")
                node.touch()
                last_clicked = get_item_degist(node)
                return True
        for include, exclude in self.get_params(text=False)["keywords"].items():
            test_list = finder(root, transform=partial(
                    find_clickable_enable, text=include, exclude=exclude, obj_class=obj_class, attr="Id", loose = loose), count=[1], window_hash=w_hash, memory=self.memory)
            for node in test_list:
                logging.info(f"Click touch Id: {node.getId()}, text: {node.getText()}, key: {include}")
                node.touch()
                last_clicked = get_item_degist(node)
                return True
        for include, exclude in self.get_params()["keywords"].items():
            test_list =  finder(root, transform=partial(
                    find_clickable_enable, text=include, exclude=exclude, obj_class=obj_class, loose = loose), count=[1], window_hash=w_hash, memory=self.memory)
            for node in test_list:
                logging.info(f"Click text: {node.getText()}, Id: {node.getId()}, key: {include}")
                node.touch()
                last_clicked = get_item_degist(node)
                time.sleep(0.5)
                return True
        time.sleep(1)
        return False

    def find_input_and_fill(self, root, obj_class ,w_hash):
        for key, value in self.get_params()["input"].items():
            if isinstance(value, list):
                exclude = value[1:]
                value = value[0]
            else:
                exclude = []
            for node in finder(root, transform=partial(
                    find_clickable_enable, text=key, exclude=exclude, obj_class=obj_class), count=[1], window_hash=w_hash, memory=self.memory):
                logging.info(f"Input and fill text: {node.getText()}, Id: {node.getId()}, key: {key}, value: {value}")
                node.touch()        #不写可能会漂移
                self.d.setValue(node, value)
                # node.setText(value)
                return True
        for key, value in self.get_params(text=False)["input"].items():
            if isinstance(value, list):
                exclude = value[1:]
                value = value[0]
            else:
                exclude = []
            for node in finder(root, transform=partial(
                    find_clickable_enable, text=key, exclude=exclude, obj_class=obj_class, attr="Id"), count=[1], window_hash=w_hash, memory=self.memory):
                logging.info(f"Input and fill Id: {node.getId()}, text: {node.getText()}, key: {key}, value: {value}")
                node.touch()        #不写可能会漂移
                self.d.setValue(node, value)
                # node.setText(value)
                return True
        return False

    def find_and_scroll(self, root, obj_class):
        for node in finder(root, transform=partial(
                find_scrollable, obj_class=obj_class), count=[1]):
            # TODO:我们仅仅尝试此类型滑动
            self.scroll_from_right_to_left(node)
            return True
        return False

    def find_similar_button(self):
        pass

    def wait_for_change(self, param, last_hash):
        for _ in range(param):
            time.sleep(0.5)
            windowhash = window_hash(get_root(self.d), self.debug_hash)
            if windowhash != last_hash:
                return True
        return False


    def scroll_from_right_to_left(self, node):
        bounds = node.getBounds()
        y_mid = (bounds[0][1] + bounds[1][1])/2
        x = bounds[0][0]
        w = bounds[1][0] - bounds[0][0]
        self.d.shell("input swipe {} {} {} {} 100".format(
            x + (w/5)*4, y_mid, x + w/5, y_mid))

    def scroll_down(self, w, h):
        w = self.d.d.display['width']
        h = self.d.d.display['height']
        self.d.shell("input swipe {} {} {} {} 100".format(
            w / 2, (h / 3) * 2, w / 2, h / 3))

    def scroll_up(self, w=0, h=0):
        w = self.d.d.display['width']
        h = self.d.d.display['height']
        self.d.shell("input swipe {} {} {} {} 100".format(
            w / 2, h / 3, w / 2, (h / 3) * 2))

    def scroll_right(self, w, h):
        self.d.shell("input swipe {} {} {} {} 100".format(
            w / 5, h / 2, (w / 5 * 4), h / 2))

    def mainly_scrollable(self, root):
        node_list = finder(root, lambda v: True)
        w = self.d.d.display['width']
        h = self.d.d.display['height']
        for node in node_list:
            if node.isScrollable():
                nw = node.getWidth()
                nh = node.getHeight()
                if nw >= (w*7)/8 and nh >= (h*4)/5:
                    return True
        return False

    def dumb_interaction(self, deep=False):
        click_command = ""
        w = int(self.d.display.y)
        h = int(self.d.display.x - self.d.display.statusbar)
        if bool(random.getrandbits(1)):
            self.scroll_up(w, h)
        else:
            self.scroll_down(w, h)
        self.scroll_right(w, h)
        if deep:
            base = (10, 5)
        else:
            base = (6, 3)
        for y in reversed(range(int(h/base[0]), h, int(h/base[0]))):
            for x in range(int(w/base[1]), w, int(w/base[1])):
                click_command += "input tap {} {};".format(x, y)
        self.d.shell(click_command)

    def smart(self):
        futile = -1
        back_key = 2
        app_closed = 0
        loose = False
        time.sleep(8)
        last_scroll = ""
        last_window = ""
        start = int(time.time())
        for _ in range(0, 100):
            if os.path.exists("./skip"):
                os.remove("./skip")
                break
            if int(time.time()) - start > 600:  # 600
                logging.warning(f"Package {self.p} test : timeout")
                break
            if self.d.is_app_crashed(self.p):
                with open("out/"+self.p+"/crash-"+self.stage+"-"+str(int(time.time()))+".txt", "a") as f:
                    f.write(self.d.shell('logcat -d *:E -t \''+datetime.datetime.fromtimestamp(
                        self.t).strftime('%m-%d %H:%M:%S.0')+'\'|base64')+"\n")
                    self.d.shell('input keyevent KEYCODE_BACK')
            if self.d.is_app_hangs(self.p):
                with open("out/"+self.p+"/hang-"+self.stage+"-"+str(int(time.time()))+".txt", "a") as f:
                    f.write(str(int(time.time()))+"\n")
                    self.d.shell('input keyevent KEYCODE_BACK')

            self.d.d.shell(
                "am broadcast -n com.research.helper/.SendGPS -e lat 45.4950378 -e lon -73.5779508 -e accurate 0.5 -e alt 5")

            try:

                if not self.d.is_app_open(self.p):
                    if app_closed >= 3:
                        break
                    app_closed += 1
                    self.d.run_app(self.p, close=False)

                memory_snapshot = len(str(self.memory))
                self.d.wait_if_internet_isnt_available()
                self.d.d.wake()

                root = get_root(self.d)
                print("**---++----")
                changed = False

                before_hash = window_hash(root, self.debug_hash)
                for _ in range(0, 10):      #"android.widget.autocompletetextview" 无法set
                    if self.find_input_and_fill(root, obj_class=["android.widget.edittext", "android.widget.autocompletetextview"], w_hash = before_hash):
                        self.d.close_keyboard()
                        changed = True  # 填写后会有组建变成enable,但是先不要立即更新，填入后组件可能更新
                        if self.mainly_scrollable(root):
                            # time.sleep(1)
                            self.scroll_up()  # 填写后界面可能变动
                            time.sleep(0.5)


                    else:       #TODO: 应该没啥问题吧
                        break
                if changed:
                    root = get_root(self.d)
                    # changed = False

                if last_scroll != window_hash(root):
                    print("in scroll")
                    for _ in range(0, 4):
                        if self.find_and_scroll(root, obj_class=["androidx.viewpager.widget.viewpager"]):
                            root = get_root(self.d)
                            cur_hash = window_hash(root, self.debug_hash)
                            if cur_hash != before_hash:     #something new
                                break
                        else:
                            break
                    last_scroll = window_hash(root)

                for _ in range(0, 10):
                    if finder(root, transform=partial(
                            find_clickable_enable, text="9", obj_class=["android.widget.button"], click=True), count=[1], window_hash=window_hash(root, self.debug_hash)):
                        root = get_root(self.d)
                    else:
                        break

                windowhash = window_hash(root, self.debug_hash)
                # TODO: 是否需要：此时界面没有变化，那么可以认为刚才的填入操作也在此页面完成了
                # if not click_change and windowhash != before_hash:
                #     if windowhash not in self.memory:
                #         self.memory[windowhash] = self.memory[before_hash]
                #     else:
                #         self.memory[windowhash].update(self.memory[before_hash])

                if not self.d.is_app_open(self.p):
                    if app_closed >= 3:
                        break
                    app_closed += 1
                    self.d.run_app(self.p, close=False)
                    continue

                last_window = window_hash(root)
                fct = self.find_and_click_by_text(
                    root, obj_class=["android.widget.checkedtextview", "android.view.view", "android.widget.button", "android.widget.checkbox", "android.widget.textview", "android.widget.imageview", "android.widget.imagebutton","android.widget.linearlayout", "android.widget.relativelayout", "android.widget.framelayout"], loose = loose)
                logging.debug(f"After {fct} click, loose {loose}, {windowhash} mem: "+show_dbg(self.memory, self.debug_hash))


                if memory_snapshot == len(str(self.memory)):
                    logging.debug("Futile:"+str(futile))
                    if futile >= 4:
                        if back_key <= 0:
                            break
                        futile -= 1
                        self.d.shell('input keyevent KEYCODE_BACK')
                        time.sleep(1)
                        if not self.d.is_app_open(self.p):
                            break
                        back_key -= 1
                    elif futile == 3:
                        if not loose:
                            loose = True  # 尝试宽松模式，且futile依旧是3,不进行sleep
                            continue
                        self.dumb_interaction()
                        loose = False  # 回到严格模式
                    futile += 1
                    time.sleep(abs(futile)/2) # TODO:检查界面是否有(较大)变化，决定是否再等一会
                    logging.debug("xxxxxx")
                else:
                    logging.debug("aaaaaa")
                    back_key = 3
                    futile = 1
                    if window_hash(get_root(self.d)) != last_window:
                        loose = False  # 回到严格模式
            except ValueError as ee:
                logging.warning(f"Error {ee} in smart")
                self.dumb_interaction()
                if back_key <= 0:
                    break

                self.d.shell('input keyevent KEYCODE_BACK')
                back_key -= 1
            except RuntimeError:
                self.dumb_interaction(deep=True)
                # self.d.shell('input keyevent KEYCODE_BACK')
            # logging.debug(self.memory)
        # time.sleep(20)
        # finder(root, transform=partial(find_button_click, text="Update"))
        # logging.debug(self.d.vc.dump())
