from app import app,database,dni_local
from tempfile import TemporaryDirectory
from pathlib import Path
import secrets,hashlib,re
from unittest.mock import patch
from contextlib import nullcontext
def check():
    app.testing=True
    c=app.test_client()
    d=database()
    try:
        with TemporaryDirectory() as tmp,patch.object(dni_local,"folder",Path(tmp)),patch("app.database",lambda:nullcontext(d)):
            (Path(tmp)/'clave.bin').write_bytes(secrets.token_bytes(32))
            d.execute("update sigad.evaluations set enabled=true where stage in ('pretest','postest')")
            assert c.get('/admin/respuestas').status_code==302
            number="00123456"
            for stage in ('pretest','postest'):
                path='/'+stage+'?orden=BA'
                html=c.get(path).text
                assert html.count('name="answer"')==20 and html.index('name="dni"')>html.rindex('name="answer"')
                data={k:re.search('name="'+k+'"[^>]*value="([^"]+)',html)[1] for k in ('csrf_token','version')}
                data.update(answer=[stage+str(i) for i in range(20)],consent='v4',dni='BAD')
                assert c.post(path,data=data).status_code==400
                data['dni']=number
                if stage=='postest':
                    assert c.post(path,data=dict(data,dni="00001002")).status_code==409
                result=c.post(path,data=data)
                assert result.status_code==200,result.status_code
                assert c.post(path,data=data).status_code==409
            pid=d.execute("select id from sigad.participants where dni_hash=%s",(dni_local.token(number),)).fetchone()["id"]
            with c.session_transaction() as session:session["admin"]=True
            assert "Registro automático" in c.get("/admin?tab=personas").text
            assert number not in c.get("/export").text
            records=d.execute("select evaluation_id,count(*) n from sigad.responses where session_id in (select id from sigad.sessions where participant_id=%s) group by evaluation_id",(pid,)).fetchall()
            assert {x['evaluation_id']:x['n'] for x in records}=={'pre_b':20,'post_a':20}
            print("OK 20+20")
    finally:
        d.rollback()
        d.close()
if __name__=='__main__':check()

