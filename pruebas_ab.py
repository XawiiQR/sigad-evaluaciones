"""Dos formas paralelas propuestas para revisión antes de su aplicación."""

def material(form, legacy=False):
    if form=="A":
        name,v,u,x,y,base="Bicicletas públicas","viajes","viajes","Norte","Sur",100
    else:
        name,v,u,x,y,base="Energía eléctrica","consumo_kwh","kWh","Oeste","Este",200
    data=f"fecha,zona,{v},temperatura_c\n"
    for i,(a,b) in enumerate(zip([0,4,None,8,12,16,80],[20,22,24,26,28,30,32]),1):
        if form=="B":
            a=[14,None,10,6,18,94,2][i-1]
            b=[40,28,38,34,30,36,32][i-1]
        for zone,n in [(x,a),(y,b)]:
            data+=f"2026-06-{i:02},{zone},{'' if n is None else base+n},{18+i}\n"
    low,high=(110,126) if form=="A" else (212,234)
    goal=f"Comparar el valor diario típico de {v} entre {x} y {y} del 1 al 7 de junio de 2026."
    items=[
    f"{name}. Formula una pregunta de comparación entre zonas que puedas responder con el CSV. Indica qué quieres conocer.",
    "¿Qué representa una fila? Indica el periodo y las zonas que cubre el archivo.",
    f"Para estudiar la relación entre temperatura y {v} por zona durante todo el periodo, escribe los nombres de las tres columnas necesarias.",
    f"«¿Por qué aumentó {v} en 2024?» Explica una limitación de esta pregunta y reformúlala para comparar varias observaciones disponibles.",
    f"Objetivo: {goal} ¿Qué columnas conservarías en tu plan? Justifica incluir o descartar temperatura_c.",
    f"Revisa {v}. Cuenta los datos ausentes y los valores inusualmente altos. ¿Qué harías con cada caso y cómo afectaría a la comparación?",
    f"Para comparar el valor típico de {v}, alguien propone codificar las zonas como 1 y 2 y promediar esos códigos. ¿Qué harías y por qué?",
    f"Para responder al objetivo «{goal}», elige un resumen numérico y un gráfico. Explica tu estrategia.",
    f"Plan de referencia: mantener los valores extremos verificados y excluir solo registros sin {v}. Escribe en orden los valores que quedan en {x}.",
    f"Un compañero sustituyó el dato ausente de {x} por cero. Corrige ese registro sin inventar una medición y describe un efecto del cambio sobre el análisis.",
    f"Al excluir las filas sin {v}, informa dos indicadores antes y después: número total de filas y número de faltantes.",
    f"¿Cómo podría cambiar la comparación si el día sin medición en {x} hubiera tenido un valor especialmente alto?",
    f"Para comparar {v} entre zonas, elige entre un diagrama de cajas por zona y un histograma conjunto. Justifica tu elección.",
    f"Antes de comparar medias, comprueba dos condiciones en el CSV: número de observaciones válidas por zona y presencia de valores extremos. Cita los resultados.",
    f"Las medianas diarias son {low} {u} en {x} y {high} {u} en {y}. ¿Qué zona tiene la mayor mediana y por cuánto? Incluye la unidad.",
    f"Para comparar el valor típico de {v} por zona, ¿qué conservarías de esta lista: temperatura máxima, medianas por zona, cantidad de registros válidos por zona y fecha de descarga? Justifica.",
    f"Responde en una frase: ¿en qué zona fue mayor la mediana diaria de {v} durante la semana observada? Usa {x} = {low} y {y} = {high} {u}.",
    f"Respalda con cifras estas dos afirmaciones: {y} tiene mayor mediana y {x} tiene menor cobertura. Medianas: {x} = {low}, {y} = {high} {u}. Consulta el CSV para la cobertura.",
    "¿Qué limitación concreta de estos registros impide extender la conclusión a todo el año? Explica su efecto.",
    f"Reescribe con prudencia esta afirmación: «Estar en {y} causa que {v} siempre sea mayor». Usa el resultado de las medianas y delimita el periodo."
    ]

    if not legacy:
        items[0]=f"{name}. Formula una pregunta que compare el valor diario típico de {v} entre {x} y {y} durante la semana del CSV. Indica qué quieres averiguar."
        items[16]=f"Retoma tu pregunta 1 y respóndela en una frase que compare ambas zonas durante el periodo observado. Si tu pregunta no se puede responder, usa esta pregunta de referencia: ¿en qué zona fue mayor la mediana diaria de {v} del 1 al 7 de junio de 2026?"
        items[17]="¿Qué datos respaldan tu conclusión de la pregunta 17? Justifica la comparación con las medianas de ambas zonas y explica si las dos tienen la misma cobertura usando los días con datos válidos."
        items[18]="¿Qué limitación de estos registros afecta tu conclusión? Explica por qué importa al extenderla a todo el año."
        items[19]=f"Alguien afirma que la zona por sí sola hace que {v} siempre sea mayor. Reescribe la afirmación usando las medianas observadas, sin asegurar causalidad y delimitando el periodo."
    return name,data,items


def actualizar_forma(qs,form):
    if form not in ("A","B"):
        return
    if [q["prompt"] for q in qs]==material(form,legacy=True)[2]:
        for q,prompt in zip(qs,material(form)[2]):
            q["prompt"]=prompt


if __name__=="__main__":
    from app import database
    with database() as d:
        for form in "AB":
            name,data,items=material(form)
            assert len(items)==20
            did=d.execute("insert into sigad.datasets(name,csv_text) values(%s,%s) returning id",(name,data)).fetchone()["id"]
            for prefix in ("pre","post"):
                eid=prefix+"_"+form.lower()
                e=d.execute("select * from sigad.evaluations where id=%s for update",(eid,)).fetchone()
                if not e or e["dataset_id"] or e["enabled"] or d.execute("select 1 from sigad.questions where evaluation_id=%s union all select 1 from sigad.sessions where evaluation_id=%s",(eid,eid)).fetchone():
                    raise SystemExit("Se canceló la carga para conservar el contenido existente.")
                d.execute("update sigad.evaluations set dataset_id=%s where id=%s",(did,eid))
                for i,text in enumerate(items,1):
                    d.execute("insert into sigad.questions(evaluation_id,position,skill,prompt) values (%s,%s,%s,%s)",(eid,i,f"K{i:02}",text))
    print("Carga completa. Pruebas cerradas.")

