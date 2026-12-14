from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).with_name(".env"), interpolate=False)

import hashlib, re, secrets, os, getpass
from datetime import timedelta
from flask import Flask, render_template_string, request, session, redirect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf import CSRFProtect
import psycopg
from waitress import serve

app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"]=True
app.config.update(SECRET_KEY=secrets.token_bytes(32), SESSION_COOKIE_SAMESITE="Strict",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=2), MAX_CONTENT_LENGTH=2500000)
CSRFProtect(app)
limits = Limiter(get_remote_address, app=app, storage_uri="memory://")

@app.after_request
def protect(response):
    response.headers["Cache-Control"]="no-store"
    response.headers["Content-Security-Policy"]="default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'"
    return response

@app.route("/",methods=["GET","POST"])
def home():
    if request.method=="POST":
        session.clear()
        return redirect("/")
    return render_template("portal.html",mode="hub")

from flask import render_template, abort, flash, Response, url_for
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
import csv, io, functools, time

app.config["MAX_CONTENT_LENGTH"]=2500000
from dotenv import dotenv_values

def admin_password():
    if os.getenv("SIGAD_CLOUD")=="1":
        return os.environ["ADMIN_PASSWORD"]
    config=dotenv_values(Path(__file__).with_name(".env"),interpolate=False,encoding="utf-8-sig")
    return config.get("ADMIN_PASSWORD") or ""
import dni_local
from pruebas_ab import actualizar_forma

def database():
    return psycopg.connect(os.environ["DATABASE_URL"],sslmode="require",connect_timeout=8,
                           prepare_threshold=None,row_factory=dict_row)

def researcher(fn):
    @functools.wraps(fn)
    def check(*args,**kwargs):
        if not session.get("admin"):
            return redirect("/admin")
        return fn(*args,**kwargs)
    return check

@app.errorhandler(psycopg.Error)
def db_error(error):
    return "No se pudo guardar o consultar la base. Conserva esta pestaña y vuelve a intentar.",503

@app.route("/admin",methods=["GET","POST"])
@limits.limit("6 per minute",methods=["POST"])
def admin():
    if request.method=="POST":
        password=admin_password()
        if not password.strip():
            return render_template("portal.html",mode="login",error="Completa ADMIN_PASSWORD en el archivo .env y guarda los cambios."),503
        if not secrets.compare_digest(request.form.get("key","").encode(),password.encode()):
            return render_template("portal.html",mode="login",error="Contraseña incorrecta. Inténtalo otra vez."),403
        session.clear()
        session.update(admin=True)
        session.permanent=True
        return redirect("/admin")
    if not session.get("admin"):
        return render_template("portal.html",mode="login")
    with database() as d:
        exams=d.execute("""select e.*, (select count(*) from sigad.questions q where q.evaluation_id=e.id) as total,
        (select count(*) from sigad.sessions s where s.evaluation_id=e.id and s.participant_id not in (select id from sigad.participants where alias in ('P0','PRUEBA')) and submitted_at is not null) as done
        from sigad.evaluations e order by array_position(array['perfil','pretest','postest','transferencia','guiado'],stage),form""").fetchall()
        people=d.execute("""select id,alias,study_group,test_order,active,consent_at,dni_hash is not null as linked,
          (select string_agg(s.evaluation_id||case when s.submitted_at is null then ' · en curso' else ' ✓' end, ' / ' order by started_at)
           from sigad.sessions s where s.participant_id=p.id) as progress
          from sigad.participants p order by alias""").fetchall()
        stats=screening(d)
        for person in people:
            person.update(classify(person,stats.get(person["id"],{})))
    return render_template("portal.html",mode="admin",exams=exams,people=people,tab=request.args.get("tab","simple"))

@app.post("/assign")
@researcher
def assign():
    group=request.form["group"] or None
    order=request.form["seq"] or None
    if group not in (None,"sigad","control") or order not in (None,"AB","BA"): abort(400)
    with database() as d:
        p=d.execute("select * from sigad.participants where alias=%s for update",(request.form["alias"],)).fetchone()
        if not p: abort(404)
        state=classify(p,screening(d,p["id"]).get(p["id"],{}))
        if group and not state["assignable"]:
            abort(409,"El grupo solo puede asignarse después de calificar el pretest para formar pares.")
        stages={r["stage"] for r in d.execute("select stage from sigad.sessions where participant_id=%s",(p["id"],))}
        if ("pretest" in stages and order!=p["test_order"]) or (stages & {"postest","transferencia","guiado"} and group!=p["study_group"]):
            abort(409,"Asignación bloqueada por una prueba iniciada.")
        d.execute("update sigad.participants set study_group=%s,test_order=%s where id=%s",(group,order,p["id"]))
    flash("Asignación guardada.")
    return redirect("/admin?tab=seleccion#personas")

def trial_digest():
    return hashlib.sha256(b"sigad:ensayo:" + dni_local.token("00000000")).digest()


@app.post("/admin/borrar-ensayo")
@researcher
def clear_trial():
    if request.form.get("confirm") != "PRUEBA":
        abort(400)
    with database() as d:
        d.execute("select pg_advisory_xact_lock(88142, 173)")
        trial = d.execute("""select id from sigad.participants
            where alias in ('P0','PRUEBA') and dni_hash=%s for update""", (trial_digest(),)).fetchone()
        if not trial:
            flash("No hay un ensayo pendiente para esta clave.")
            return redirect("/admin")
        args = (trial["id"],)
        d.execute("""delete from sigad.scores c using sigad.responses r, sigad.sessions s
            where c.response_id=r.id and r.session_id=s.id and s.participant_id=%s""", args)
        d.execute("""delete from sigad.responses r using sigad.sessions s
            where r.session_id=s.id and s.participant_id=%s""", args)
        d.execute("delete from sigad.sessions where participant_id=%s", args)
        d.execute("delete from sigad.events where participant_id=%s", args)
        d.execute("delete from sigad.participants where id=%s and alias in ('P0','PRUEBA')", args)
    flash("Ensayo eliminado. Puedes volver a probar con 00000000.")
    return redirect("/admin")


def parse_table(text):
    try:
        sep=";" if text.splitlines()[0].count(";")>text.splitlines()[0].count(",") else ","
        rows=list(csv.reader(io.StringIO(text),delimiter=sep,strict=True))
        if not 2<=len(rows)<=5001 or not 1<=len(rows[0])<=30 or any(len(r)!=len(rows[0]) for r in rows):
            raise ValueError()
        return rows
    except (IndexError,ValueError,csv.Error):
        abort(400,"Revisa el encabezado y las columnas del CSV. Máximo 5000 filas y 30 columnas.")

@app.post("/manage/<eid>")
@researcher
def manage(eid):
    if eid=="perfil": abort(403)
    with database() as d:
        e=d.execute("select * from sigad.evaluations where id=%s for update",(eid,)).fetchone()
        if not e: abort(404)
        if request.form["action"]=="toggle":
            if not e["enabled"] and not d.execute("select 1 from sigad.questions where evaluation_id=%s",(eid,)).fetchone():
                abort(400,"Primero carga las preguntas.")
            d.execute("update sigad.evaluations set enabled=not enabled where id=%s",(eid,))
        else:
            if e["enabled"] or d.execute("select 1 from sigad.sessions where evaluation_id=%s",(eid,)).fetchone():
                abort(409,"Solo puedes editar pruebas cerradas y sin intentos.")
            prompts=[p.strip() for p in request.form["prompts"].splitlines() if p.strip()]
            test=e["stage"] in ("pretest","postest")
            if not 1<=len(prompts)<=50 or (test and len(prompts)!=20):
                abort(400,"Pretest y postest requieren 20 preguntas. Otros formularios admiten de 1 a 50.")
            file=request.files.get("csv")
            if file:
                try: text=file.read().decode("utf-8-sig")
                except UnicodeError: abort(400,"Usa CSV UTF-8.")
                parse_table(text)
                did=d.execute("insert into sigad.datasets(name,csv_text) values(%s,%s) returning id",(file.filename[:100],text)).fetchone()["id"]
                d.execute("update sigad.evaluations set dataset_id=%s where id=%s",(did,eid))
            elif (test or e["stage"]=="transferencia") and not e["dataset_id"]:
                abort(400,"Adjunta el CSV de la prueba.")
            d.execute("delete from sigad.questions where evaluation_id=%s",(eid,))
            for i,prompt in enumerate(prompts,1):
                d.execute("insert into sigad.questions(evaluation_id,position,skill,prompt) values(%s,%s,%s,%s)",
                          (eid,i,f"K{i:02}" if test else None,prompt))
        flash("Cambios guardados en "+eid)
    return redirect("/admin")

@app.post("/stage/<stage>")
@researcher
def stage_switch(stage):
    if stage not in ("pretest","postest"): abort(404)
    enable=request.form["enabled"]=="1"
    with database() as d:
        exams=d.execute("select id from sigad.evaluations where stage=%s order by id for update",(stage,)).fetchall()
        if len(exams)!=2: abort(409)
        if enable:
            for x in exams:
                if d.execute("select count(*) n from sigad.questions where evaluation_id=%s",(x["id"],)).fetchone()["n"]!=20: abort(409)
        d.execute("update sigad.evaluations set enabled=%s where stage=%s",(enable,stage))
    flash("Evaluación abierta." if enable else "Evaluación cerrada.")
    return redirect("/admin")

@app.get("/vista/<form>")
@researcher
def review_form(form):
    if form not in ("a","b"):abort(404)
    with database() as d:
        qs=d.execute("select position,prompt from sigad.questions where evaluation_id=%s order by position",("pre_"+form,)).fetchall()
        data=d.execute("select csv_text from sigad.datasets join sigad.evaluations e on e.dataset_id=datasets.id where e.id=%s",("pre_"+form,)).fetchone()
    actualizar_forma(qs,form.upper())
    return render_template("portal.html",mode="review",qs=qs,form=form,rows=parse_table(data["csv_text"]) if data else [])

@app.get("/admin/respuestas")
@researcher
def records():
    stage=request.args.get("stage","pretest")
    if stage not in ("pretest","postest"):abort(400)
    alias=request.args.get("alias","")
    with database() as d:
        people=d.execute("""select p.alias,s.evaluation_id,s.submitted_at,count(r.id) as saved
          from sigad.participants p left join sigad.sessions s on s.participant_id=p.id and s.stage=%s
          left join sigad.responses r on r.session_id=s.id
          group by p.alias,s.evaluation_id,s.submitted_at order by p.alias""",(stage,)).fetchall()
        answers=d.execute("""select q.position,coalesce((select v.details->'preguntas'->>(q.position-1) from sigad.events v
            where v.participant_id=s.participant_id and v.event_type in
            ('consentimiento_v6_'||s.stage,'ensayo_v6_'||s.stage)
            order by v.occurred_at desc limit 1),q.prompt) as prompt,q.skill,r.answer,r.saved_at,c.final_score
          from sigad.participants p join sigad.sessions s on s.participant_id=p.id
          join sigad.questions q on q.evaluation_id=s.evaluation_id
          left join sigad.responses r on r.session_id=s.id and r.question_id=q.id
          left join sigad.scores c on c.response_id=r.id
          where s.stage=%s and p.alias=%s order by q.position""",(stage,alias)).fetchall() if alias else []
    return render_template("portal.html",mode="records",people=people,answers=answers,stage=stage,alias=alias)

@app.get("/export")
@researcher
def export():
    out=io.StringIO()
    writer=csv.writer(out)
    writer.writerow(["Código","Prueba","Posición","Habilidad","Respuesta","Entrega","Nota final"])
    with database() as d:
        for row in d.execute("""select p.alias,s.evaluation_id,q.position,q.skill,coalesce((select v.details->'preguntas'->>(q.position-1) from sigad.events v
            where v.participant_id=s.participant_id and v.event_type in
            ('consentimiento_v6_'||s.stage,'ensayo_v6_'||s.stage)
            order by v.occurred_at desc limit 1),q.prompt) as prompt,r.answer,s.submitted_at,c.final_score
        from sigad.sessions s join sigad.participants p on p.id=s.participant_id
        join sigad.questions q on q.evaluation_id=s.evaluation_id
        left join sigad.responses r on r.session_id=s.id and r.question_id=q.id
        left join sigad.scores c on c.response_id=r.id where p.alias not in ('P0','PRUEBA') and s.stage in ('pretest','postest') order by 1,2,3"""):
            writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v for v in row.values()])
    return Response("\ufeff"+out.getvalue(),mimetype="text/csv",headers={"Content-Disposition":"attachment; filename=sigad.csv"})

@app.get("/filtro")
def filtro():
    return render_template("filtro.html")

@app.get("/admin/perfil")
@researcher
def preview():
    return render_template("portal.html",mode="preview",qs=[])

def screening(d, pid=None):
    sql="""select s.participant_id,
      bool_or(s.stage='pretest' and s.submitted_at is not null) as tested,
      count(c.final_score) filter(where s.stage='pretest') as graded,
      sum(c.final_score) filter(where s.stage='pretest') as total
      from sigad.sessions s left join sigad.responses r on s.id=r.session_id
      left join sigad.questions q on q.id=r.question_id
      left join sigad.scores c on c.response_id=r.id"""
    if pid: sql+=" where s.participant_id=%s"
    return {r["participant_id"]:r for r in d.execute(sql+" group by s.participant_id",(pid,) if pid else ())}

def classify(p,r):
    if not p["active"]: state="Inactivo"
    elif not r.get("tested"): state="Pretest pendiente"
    elif r["graded"]!=20: state="Por calificar"
    else: state="Calificado"
    return dict(state=state,apt=bool(p["active"]),assignable=state=="Calificado",tested=r.get("tested"),total=r.get("total") if r.get("graded")==20 else None)

from evaluador import PHASES, criteria, groq_key, VERSION, ReviewError, reference, suggest, summary


@app.get("/admin/resultados")
@researcher
def results():
    with database() as d:
        rows=d.execute("""select p.alias,s.stage,s.evaluation_id,
          array_agg(c.final_score order by q.position) as notas
          from sigad.participants p join sigad.sessions s on s.participant_id=p.id
          join sigad.questions q on q.evaluation_id=s.evaluation_id
          left join sigad.responses r on r.question_id=q.id and r.session_id=s.id
          left join sigad.scores c on c.response_id=r.id
          where s.submitted_at is not null and s.stage in ('pretest','postest')
          group by p.alias,s.stage,s.evaluation_id order by p.alias""").fetchall()
    people={}
    for row in rows:
        person=people.setdefault(row["alias"],{})
        person[row["stage"]]=dict(exam=row["evaluation_id"],score=summary(row["notas"]))
    if request.args.get("csv")=="1":
        out=io.StringIO()
        writer=csv.writer(out)
        writer.writerow(["Alias","Etapa","Forma","Total /40","Nivel provisional",*PHASES,"Cambio post-pre"])
        for alias,person in people.items():
            if alias in ("P0","PRUEBA"): continue
            pre=person.get("pretest",{}).get("score")
            for stage in ("pretest","postest"):
                entry=person.get(stage)
                if not entry or not entry["score"]: continue
                score=entry["score"]
                delta=score["total"]-pre["total"] if pre and stage=="postest" else ""
                writer.writerow([alias,stage,entry["exam"],score["total"],score["level"],*score["phases"],delta])
        return Response("\ufeff"+out.getvalue(),mimetype="text/csv",
                        headers={"Content-Disposition":"attachment; filename=resultados-sigad.csv"})
    return render_template("portal.html",mode="results",people=people,phases=PHASES)


@app.route("/calificar/<alias>",methods=["GET","POST"])
@researcher
def grade(alias):
    stage=request.args.get("stage","pretest")
    if stage not in ("pretest","postest"): abort(404)
    with database() as d:
        p=d.execute("""select p.id,p.alias,p.study_group,s.id as sid,e.form,t.csv_text,
            exists(select 1 from sigad.events v where v.participant_id=p.id
            and v.event_type=%s) as consent
            from sigad.participants p join sigad.sessions s on s.participant_id=p.id
            join sigad.evaluations e on e.id=s.evaluation_id
            left join sigad.datasets t on t.id=e.dataset_id
            where p.alias=%s and s.stage=%s and s.submitted_at is not null""",
            ("consentimiento_v6_"+stage,alias,stage)).fetchone()
        if not p: abort(404)
        qs=d.execute("""select q.position,coalesce((select v.details->'preguntas'->>(q.position-1) from sigad.events v
            where v.participant_id=s.participant_id and v.event_type in
            ('consentimiento_v6_'||s.stage,'ensayo_v6_'||s.stage)
            order by v.occurred_at desc limit 1),q.prompt) as prompt,q.skill,r.id,r.answer,c.final_score,
          c.suggested_score,c.rationale,c.model_version,c.reviewed_at
          from sigad.sessions s join sigad.questions q on q.evaluation_id=s.evaluation_id
          left join sigad.responses r on r.session_id=s.id and r.question_id=q.id
          left join sigad.scores c on c.response_id=r.id
          where s.id=%s order by q.position""",(p["sid"],)).fetchall()
    if p["alias"] in ("P0","PRUEBA"): p["consent"]=True
    if len(qs)!=20 or any(not q["id"] for q in qs):
        abort(409,"Se necesitan las 20 respuestas guardadas.")
    ref=reference(p["form"],p["csv_text"],qs)
    locked=bool(p["study_group"] and stage=="pretest")
    pending=all(q["final_score"] is None and q["suggested_score"] is None for q in qs)
    can_ai=bool(ref and pending and p["consent"] and not locked)
    if request.method=="POST":
        if locked or request.form.get("sid")!=str(p["sid"]): abort(409)
        ai=request.form.get("action")=="ai"
        if ai:
            if not can_ai or request.form.get("checked")!="yes": abort(409)
            try:
                suggestions=suggest(qs,ref,p["csv_text"])
            except ReviewError as exc:
                flash(str(exc))
                return redirect(request.url)
        else:
            grades=[request.form.get(str(q["position"]),type=int) for q in qs]
            if request.form.get("confirm")!="yes" or any(
                v not in (0,1,2) or (v and not (q["answer"] or "").strip())
                for v,q in zip(grades,qs)): abort(400)
        with database() as d:
            current=d.execute("select study_group from sigad.participants where id=%s for update",(p["id"],)).fetchone()
            if not current or (stage=="pretest" and current["study_group"]): abort(409)
            for index,q in enumerate(qs):
                if ai:
                    n,reason,model=suggestions[q["position"]]
                    saved=d.execute("""insert into sigad.scores
                        (response_id,suggested_score,rationale,model_version,rubric_version)
                        values(%s,%s,%s,%s,%s) on conflict(response_id) do nothing""",
                        (q["id"],n,reason,model,VERSION if qs[16]["prompt"].startswith("Retoma") else "PPDAC-AB-1.0-Groq"))
                    if saved.rowcount!=1: abort(409)
                else:
                    d.execute("""insert into sigad.scores(response_id,final_score,reviewed_at)
                        values(%s,%s,now()) on conflict(response_id) do update
                        set final_score=excluded.final_score,reviewed_at=now()""",(q["id"],grades[index]))
        flash("Sugerencias listas para revisar." if ai else "Calificación confirmada.")
        return redirect(url_for("grade",alias=alias,stage=stage) if ai else url_for("results"))
    for q in qs:
        q["selected"]=q["final_score"] if q["final_score"] is not None else (
            q["suggested_score"] if (q["answer"] or "").strip() else 0)
    return render_template("portal.html",mode="grade",qs=qs,p=p,stage=stage,ref=ref,
        rules=criteria(qs),locked=locked,can_ai=can_ai,configured=bool(groq_key()),
        proposal=summary([q["suggested_score"] for q in qs]),final=summary([q["final_score"] for q in qs]))


@app.route("/pretest",methods=["GET","POST"])
@app.route("/postest",methods=["GET","POST"])
@limits.limit("30 per minute",methods=["POST"])
def assessment():
    stage=request.path[1:]
    demo=request.args.get("ensayo")=="P0"
    if demo and (not session.get("admin") or stage!="pretest" or request.args.get("orden","AB")!="AB"):
        abort(403)
    seq=request.args.get("orden","AB").upper()
    if seq not in ("AB","BA"):abort(400)
    variant=seq[int(stage=="postest")]
    eid=("pre_" if stage=="pretest" else "post_")+variant.lower()
    with database() as d:
        e=d.execute("select * from sigad.evaluations where id=%s and enabled for share",(eid,)).fetchone()
        if not e:
            if request.method=="POST": return {"error":"La evaluación está cerrada. Avisa al investigador."},409
            return render_template("portal.html",mode="closed",stage=stage)
        qs=d.execute("select id,position,prompt from sigad.questions where evaluation_id=%s order by position",(eid,)).fetchall()
        if len(qs)!=20:abort(409)
        actualizar_forma(qs,e["form"])
        version=hashlib.sha256(str([(str(q["id"]),q["prompt"]) for q in qs]).encode()).hexdigest()
        if demo:
            version="P0-"+version
        if request.method=="GET":
            data=d.execute("select name,csv_text from sigad.datasets where id=%s",(e["dataset_id"],)).fetchone()
            sample=None
            if demo:
                from pruebas_ab import material
                _,csv_a,prompts=material("A")
                if not data or data["csv_text"].splitlines()!=csv_a.splitlines() or [q["prompt"] for q in qs]!=prompts:
                    abort(409,"El ensayo requiere la forma A original.")
                sample=["¿En qué zona se usa más la bicicleta, en el Norte o en el Sur? Quiero saber dónde hacen más viajes.","Cada fila son los viajes de una zona en un día. Son de junio.","Temperatura, viajes y fecha.","No hay datos del 2024. Yo preguntaría cuántos viajes hubo en junio.","Me quedaría con zona y viajes. No creo que necesite la temperatura.","Vi un espacio vacío y un 180 que me parece muy alto. Quitaría ambos para que no cambien el promedio.","Sí usaría 1 y 2 porque así es más fácil sacar un promedio en Excel.","Sacaría un promedio por zona y pondría dos barras para ver cuál es más alta.","100, 104, 108, 112, 116, 180","Pondría el promedio de los otros días para completar el espacio.","Había 14 filas y quedarían 13.","Subiría el promedio del Norte y tal vez se acercaría al del Sur.","Un histograma para ver qué cantidades se repiten más.","Conté 6 datos en el Norte y 7 en el Sur. En el Norte hay uno de 180 que se aleja del resto.","Sur 16 viajes","Solo guardaría las medianas porque con eso ya puedo comparar.","Esta semana la mediana fue mayor en el Sur, con 126 viajes.","El Sur tiene 126 y el Norte 110. Al Norte le falta un dato.","Solo tenemos una semana. En vacaciones la gente podría usar menos las bicicletas y el resultado del año podría ser distinto.","Creo que en el Sur hay más viajes porque debe vivir más gente."]
            return render_template("portal.html",mode="exam",qs=qs,e=e,version=version,data=data,sample=sample,
                rows=parse_table(data["csv_text"]) if data else [])
        if request.form.get("version")!=version:
            return {"error":"La prueba cambió. Consulta al investigador antes de recargar."},409
        if request.form.get("consent")!="v6":abort(400)
        answers=request.form.getlist("answer")
        if len(answers)!=20 or any(len(a)>5000 for a in answers) or not any(a.strip() for a in answers):
            return {"error":"Revisa tus respuestas antes de entregar."},400
        number=request.form.get("dni","").strip()
        if not dni_local.valid(number):
            return {"error":"Escribe los ocho dígitos de tu DNI."},400
        if demo and number!="00000000": abort(400)
        trial = number == "00000000"
        if trial and not session.get("admin"):
            return {"error":"Este número está reservado para ensayos del administrador."},403
        digest = trial_digest() if trial else dni_local.token(number)
        # Serialize first-time allocations and check again after waiting for the lock.
        d.execute("select pg_advisory_xact_lock(88142, 173)")
        person=d.execute("select id,test_order,active from sigad.participants where dni_hash=%s for update",(digest,)).fetchone()
        if trial and not person and stage=="pretest":
            if d.execute("select 1 from sigad.participants where alias in ('P0','PRUEBA')").fetchone():
                return {"error":"Ya existe un ensayo. Revísalo en el administrador."},409
            person=d.execute("""insert into sigad.participants(alias,code_hash)
                values ('P0',%s) returning id,test_order,active""",(secrets.token_bytes(32),)).fetchone()
        elif not person and stage=="pretest":
            if d.execute("select count(*) n from sigad.participants where dni_hash is not null and alias not in ('P0','PRUEBA')").fetchone()["n"]>=15:
                return {"error":"Se alcanzó el cupo de 15 registros. Consulta al investigador."},409
            person=d.execute("""select id,test_order,active from sigad.participants p
                where active and dni_hash is null and consent_at is null and study_group is null
                and (test_order is null or test_order=%s)
                and not exists (select 1 from sigad.sessions s where s.participant_id=p.id)
                and not exists (select 1 from sigad.events v where v.participant_id=p.id)
                order by alias limit 1 for update""",(seq,)).fetchone()
            if not person:
                # Keep unrelated legacy sessions separate from the 15 study slots.
                person=d.execute("""insert into sigad.participants(alias,code_hash)
                    select 'P'||n::text,%s from generate_series(16,999) as g(n)
                    where not exists(select 1 from sigad.participants where alias='P'||n::text)
                    order by n limit 1 returning id,test_order,active""",(secrets.token_bytes(32),)).fetchone()
        if not person or not person["active"]:
            return {"error":"No se pudo asociar la entrega. Revisa tu DNI y confirma que entregaste el pretest."},409
        pid=person["id"]
        existing=d.execute("select stage,submitted_at from sigad.sessions where participant_id=%s",(pid,)).fetchall()
        if any(r["stage"]==stage for r in existing):
            return {"error":"Ya existe un intento para este participante. No se ha sobrescrito."},409
        if stage=="postest" and not any(r["stage"]=="pretest" and r["submitted_at"] for r in existing):
            return {"error":"Este participante aún no tiene un pretest entregado. Consulta al investigador."},409
        if person["test_order"] and person["test_order"]!=seq:
            return {"error":"El enlace no corresponde a la secuencia asignada. Conserva la pestaña y consulta al investigador."},409
        d.execute("update sigad.participants set dni_hash=%s,consent_at=coalesce(consent_at,now()),test_order=%s where id=%s",(digest,seq,pid))
        d.execute("""insert into sigad.events(participant_id,event_type,details) values(%s,%s,%s)""",
            (pid,('ensayo_v6_' if trial else 'consentimiento_v6_')+stage,
             Jsonb({"preguntas":[q["prompt"] for q in qs]})))
        sid=d.execute("""insert into sigad.sessions(participant_id,evaluation_id,stage,started_at,submitted_at)
            values(%s,%s,%s,now()-(%s * interval '1 second'),now()) returning id""",
            (pid,eid,stage,min(86400,max(0,request.form.get("elapsed",0,type=int))))).fetchone()["id"]
        with d.cursor() as cur:
            cur.executemany("insert into sigad.responses(session_id,question_id,evaluation_id,answer) values (%s,%s,%s,%s)",
                [(sid,q["id"],eid,Jsonb(a.strip())) for q,a in zip(qs,answers)])
    return {"saved":True}

if __name__=="__main__":
    import webbrowser
    print("Panel http://127.0.0.1:5080/admin")
    if not os.getenv("DATABASE_URL"):
        os.environ["DATABASE_URL"]=getpass.getpass("URI PostgreSQL de Supabase (oculta): ").strip()
    try:
        with psycopg.connect(os.environ["DATABASE_URL"],sslmode="require",connect_timeout=8) as db:
            print("Participantes activos:",db.execute("select count(*) from sigad.participants where active").fetchone()[0])
    except (psycopg.Error,ValueError):
        raise SystemExit("No se pudo conectar. Comprueba la URI, la contraseña y los permisos de lectura.")
    print("http://127.0.0.1:5080")
    webbrowser.open("http://127.0.0.1:5080")
    serve(app,host="127.0.0.1",port=5080)

