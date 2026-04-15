from datetime import datetime
import os
import shutil
import time
import sys

from device import get_active_devices

import logging

# logging.basicConfig(level=logging.DEBUG)
root = logging.getLogger()
root.setLevel(logging.DEBUG)

console_handler = logging.StreamHandler(sys.stdout)  # 也终端日志
console_handler.setLevel(logging.DEBUG)
# console_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
# console_handler.setFormatter(console_formatter)
root.addHandler(console_handler)

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

def main():
    try:
        devices = get_active_devices()
    except:
        _, value, _ = sys.exc_info()
        logging.debug(value)
        sys.exit(1)

    cdevice = devices[0]
    print(cdevice.d.serialno)
    cdevice.close_all_apps()

    with open("packages.txt", "r") as packages:
        for _i, pkg_name in enumerate(packages.read().splitlines()):
            if not pkg_name:
                break

            log_file = f'./log/{timestamp}/{pkg_name}.log'
            log_dir = os.path.dirname(log_file)
            os.makedirs(log_dir, exist_ok=True)

            file_handler = logging.FileHandler(log_file)
            file_handler.setLevel(logging.INFO)
            formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
            file_handler.setFormatter(formatter)
            root.addHandler(file_handler)

            if (not os.path.exists("out/" + pkg_name + "/" + pkg_name + ".pcap") or not os.path.exists(
                    "out/" + pkg_name + "/mitmdump")):
                if os.path.exists("out/" + pkg_name + "/"):
                    for f in os.listdir("out/" + pkg_name + "/"):
                        if f.endswith('.png') or f.endswith('.txt') or f.endswith('.lock'):
                            os.remove("out/" + pkg_name + "/" + f)
                    if os.path.exists("out/" + pkg_name + "/mitmdump"):
                        os.remove("out/" + pkg_name + "/mitmdump")
                    if os.path.exists("out/" + pkg_name + "/files-1"):
                        shutil.rmtree("out/" + pkg_name + "/files-1")
                    if os.path.exists("out/" + pkg_name + "/files-2"):
                        shutil.rmtree("out/" + pkg_name + "/files-2")
                    if os.path.exists("out/" + pkg_name + "/" + pkg_name + ".pcap"):
                        os.remove("out/" + pkg_name + "/" + pkg_name + ".pcap")
                elif os.path.exists("out/" + pkg_name + ".fail"):
                    continue
            else:
                continue

            if not cdevice.install_app(pkg_name, reinstall=False):
                continue


            logging.info(f"Start testing : {pkg_name}")

            cdevice.close_all_apps()

            cdevice.store_app(pkg_name)
            cdevice.grant_app_permissions(pkg_name)

            analysis_time = int(time.time())
            with open("out/" + pkg_name + "/time.txt", "a") as f:
                f.write("s1+:" + str(analysis_time) + "\n")

            mitm = cdevice.start_mitm(pkg_name, "autodbg9")

            try:
                cdevice.run_app(pkg_name)
                cdevice.start_interaction(pkg_name, 1, analysis_time)
                cdevice.close_app(pkg_name)
                cdevice.stop_mitm(mitm)
            except:
                # cdevice.close_app(pkg_name)
                cdevice.stop_mitm(mitm)
            cdevice.close_all_apps()

            logging.info(f"Stop testing : {pkg_name}")

            file_handler.close()
            root.removeHandler(file_handler)


if __name__ == '__main__':
    main()






