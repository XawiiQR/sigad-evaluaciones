from app import database, Jsonb
questions=[
("¿Has aprobado algún curso de estadística aplicada?",["Sí","No"]),
("¿Has realizado un proyecto completo de análisis de datos, desde formular una pregunta hasta comunicar conclusiones?",["Sí","No"]),
("Durante los últimos tres meses, ¿con qué frecuencia has usado Excel?",["Nunca","Menos de una vez por semana","De uno a tres días por semana","Cuatro o más días por semana","Prefiero no responder"]),
("¿Has utilizado Python, R, Power BI u otra herramienta similar para analizar datos?",["Sí","No","Prefiero no responder"]),
("¿Cómo describirías tu experiencia en análisis de datos?",["Sin experiencia","Básica","Intermedia","Avanzada","Prefiero no responder"]),
("¿Has utilizado inteligencia artificial para realizar análisis de datos?",["Sí","No","Prefiero no responder"])]
if __name__=="__main__":
    with database() as db:
        e=db.execute("select enabled from sigad.evaluations where id='perfil' for update").fetchone()
        if not e or e['enabled'] or db.execute("select 1 from sigad.sessions where stage='perfil'").fetchone():
            raise SystemExit("Perfil no disponible para inicialización.")
        if db.execute("select 1 from sigad.questions where evaluation_id='perfil'").fetchone():
            raise SystemExit("El perfil ya tiene preguntas. No se modificaron.")
        for i,(text,opts) in enumerate(questions,1):
            db.execute("insert into sigad.questions(evaluation_id,position,prompt,options) values ('perfil',%s,%s,%s)",(i,text,Jsonb(opts)))
    print("Perfil creado y cerrado")
