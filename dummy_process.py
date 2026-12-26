import subprocess
import time


def main():
    count = 0
    while True:
        time.sleep(1)
        print(f"count = {count}", flush=True)
        count += 1


if __name__ == "__main__":
    main()

