import os, re, hmac

from pathlib import Path
folder=Path(os.getenv("LOCALAPPDATA",Path.home()))/"SiGAD-Evaluaciones"

def valid(number):
    return bool(re.fullmatch("[0-9]{8}",number))


def token(number):
    if not valid(number):
        raise ValueError("Formato inválido")
    key=bytes.fromhex(os.environ["DNI_KEY_HEX"]) if os.getenv("SIGAD_CLOUD")=="1" else (folder/"clave.bin").read_bytes()
    if len(key)!=32:
        raise RuntimeError("Revisa la clave privada del estudio")
    return hmac.digest(key,number.encode("ascii"),"sha256")
