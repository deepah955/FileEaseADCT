import sys, json, struct, base64, io
import py7zr

def read_msg():
    raw_len = sys.stdin.buffer.read(4)
    if len(raw_len) == 0:
        return None
    msg_len = struct.unpack("I", raw_len)[0]
    data = sys.stdin.buffer.read(msg_len)
    return json.loads(data.decode("utf-8"))

def send_msg(obj):
    s = json.dumps(obj).encode("utf-8")
    sys.stdout.buffer.write(struct.pack("I", len(s)))
    sys.stdout.buffer.write(s)
    sys.stdout.buffer.flush()

def do_7z(name, data_b64):
    data = base64.b64decode(data_b64)
    out = io.BytesIO()
    with py7zr.SevenZipFile(out, "w") as z:
        z.writestr(name, data)
    return base64.b64encode(out.getvalue()).decode("ascii")

def main():
    while True:
        msg = read_msg()
        if not msg:
            break
        if msg.get("op") == "compress7z":
            try:
                d = do_7z(msg["name"], msg["dataBase64"])
                send_msg({"ok": True, "dataBase64": d})
            except Exception as e:
                send_msg({"ok": False, "error": str(e)})
        else:
            send_msg({"ok": False, "error": "unknown op"})

if __name__ == "__main__":
    main()


