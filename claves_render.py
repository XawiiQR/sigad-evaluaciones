import os,subprocess
from pathlib import Path
from dotenv import dotenv_values
cfg=dotenv_values(Path(__file__).with_name(".env"),interpolate=False,encoding="utf-8-sig")
key=(Path(os.environ["LOCALAPPDATA"])/"SiGAD-Evaluaciones"/"clave.bin").read_bytes()
assert len(key)==32
cfg["DNI_KEY_HEX"]=key.hex()
print("Solo para el panel privado de Render. Nunca pegues estos datos en GitHub o en un chat.")
for name in ("DATABASE_URL","ADMIN_PASSWORD","DNI_KEY_HEX"):
    if not cfg.get(name):raise SystemExit("Falta "+name)
    input("Pulsa Enter para copiar "+name+" al portapapeles.")
    subprocess.run(["powershell.exe","-NoProfile","-Command","[Console]::InputEncoding=[Text.Encoding]::UTF8; Set-Clipboard -Value ([Console]::In.ReadToEnd())"],input=cfg[name].encode(),check=True)
    print("Listo. Pega el valor en "+name+" en Render.")
input("Tras pegar el ultimo valor pulsa Enter para limpiar el portapapeles actual.")
subprocess.run(["powershell.exe","-NoProfile","-Command","Set-Clipboard -Value ' '"])
