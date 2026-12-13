import os
from werkzeug.middleware.proxy_fix import ProxyFix
from waitress import serve

os.environ["SIGAD_CLOUD"]="1"
for name in ("DATABASE_URL","ADMIN_PASSWORD","DNI_KEY_HEX","SESSION_SECRET"):
    if not os.environ.get(name,"").strip():
        raise RuntimeError("Falta configurar "+name)
try:
    dni_key = bytes.fromhex(os.environ["DNI_KEY_HEX"])
except ValueError:
    raise RuntimeError("DNI_KEY_HEX debe contener solo caracteres hexadecimales") from None
if len(dni_key) != 32:
    raise RuntimeError("DNI_KEY_HEX debe representar 32 bytes (64 caracteres hexadecimales)")
if len(os.environ["SESSION_SECRET"]) < 32:
    raise RuntimeError("SESSION_SECRET requiere al menos 32 caracteres")
from app import app
app.config.update(SECRET_KEY=os.environ["SESSION_SECRET"], SESSION_COOKIE_SECURE=True,
                  SESSION_COOKIE_HTTPONLY=True, TEMPLATES_AUTO_RELOAD=False)
app.wsgi_app=ProxyFix(app.wsgi_app,x_proto=1,x_for=1)
if __name__=="__main__":
    serve(app,host="0.0.0.0",port=int(os.getenv("PORT","10000")),
          trusted_proxy="*",trusted_proxy_headers={"x-forwarded-for","x-forwarded-proto"},
          trusted_proxy_count=1,threads=6)
