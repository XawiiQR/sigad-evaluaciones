import os
import unittest
from unittest.mock import patch
import evaluador as ev


class GradingTests(unittest.TestCase):
    def setUp(self):
        self.data, self.qs, self.ref = self.instrument("A")

    def instrument(self, form):
        _, data, prompts = ev.material(form)
        qs = [dict(position=i, skill=f"K{i:02}", prompt=q, answer="Ejemplo")
              for i,q in enumerate(prompts,1)]
        return data, qs, ev.reference(form,data,qs)

    def test_reference(self):
        for form, delta, answer in [("A",16,"Sur 16 viajes"),("B",22,"Este 22 kWh")]:
            data, qs, ref = self.instrument(form)
            self.assertEqual(ref["diferencia"],delta)
            self.assertEqual(ev.automatic(15,answer,ref)[0],2)
            self.assertIsNone(ev.automatic(15,answer+" incorrecto",ref))
            series = ", ".join(map(str,ref["valores"][ref["primera"]]))
            self.assertEqual(ev.automatic(9,series,ref)[0],2)
            self.assertIsNone(ev.reference(form,data+"extra",qs))
            qs[0]["prompt"] = "Otro"
            self.assertIsNone(ev.reference(form,data,qs))

    def test_legacy(self):
        from pruebas_ab import actualizar_forma
        for form in ("A","B"):
            data,qs,ref=self.instrument(form)
            for q,prompt in zip(qs,ev.material(form,legacy=True)[2]):
                q["prompt"]=prompt
            self.assertEqual(ev.reference(form,data,qs),ref)
            self.assertEqual(ev.criteria(qs),ev.RULES)
            actualizar_forma(qs,form)
            self.assertIn("pregunta 1",qs[16]["prompt"])
            self.assertIn("pregunta 17",qs[17]["prompt"])
            self.assertNotEqual(ev.criteria(qs),ev.RULES)

    def test_ranges(self):
        self.assertIsNone(ev.summary([2]*19+[None]))
        for total in range(41):
            values = ([2]*(total//2)+[1]*(total%2)+[0]*20)[:20]
            result = ev.summary(values)
            self.assertEqual(sum(result["phases"]),total)
            expected = "Inicial" if total<=10 else "Básico" if total<=20 else "Intermedio" if total<=30 else "Avanzado"
            self.assertEqual(result["level"],expected)

    @patch.dict(os.environ,GROQ_API_KEY="mock")
    @patch("evaluador.query_model")
    def test_validation(self,query):
        self.qs[0]["answer"]=" "
        rows=[dict(item=i,nota=1,motivo="Parcial") for i in range(2,21)]
        query.return_value=rows
        result=ev.suggest(self.qs,self.ref,self.data)
        self.assertEqual(result[1][0],0)
        self.assertEqual(len(query.call_args.args[0]),19)
        for bad in [rows[:-1],rows+rows,rows[:-1]+[dict(item=20,nota=3,motivo="x")]]:
            query.return_value=bad
            with self.assertRaises(ev.ReviewError):
                ev.suggest(self.qs,self.ref,self.data)
        query.reset_mock()
        self.qs[0]["answer"]="12345678"
        with self.assertRaises(ev.ReviewError):
            ev.suggest(self.qs,self.ref,self.data)
        query.assert_not_called()


if __name__=="__main__":
    unittest.main()
