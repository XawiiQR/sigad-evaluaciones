from pathlib import Path
from getpass import getpass
from werkzeug.security import generate_password_hash, check_password_hash

FILE = Path(__file__).with_name(".admin_hash")

def verify(password):
    return bool(password and len(password)<=256 and FILE.is_file() and
                check_password_hash(FILE.read_text(encoding="ascii").strip(), password))

def configure():
    print("Configura tu contraseña de administrador de SiGAD. No se mostrará al escribir.")
    while True:
        password=getpass("Nueva contraseña (12 a 256 caracteres): ")
        if not 12<=len(password)<=256 or not password.strip():
            print("Usa entre 12 y 256 caracteres.")
            continue
        if password!=getpass("Repite la contraseña: "):
            print("Las contraseñas no coinciden.")
            continue
        tmp=FILE.with_suffix(".tmp")
        tmp.write_text(generate_password_hash(password,method="scrypt"),encoding="ascii")
        tmp.replace(FILE)
        print("Contraseña guardada. Reinicia SiGAD si estaba abierto.")
        return

if __name__=="__main__":
    configure()
