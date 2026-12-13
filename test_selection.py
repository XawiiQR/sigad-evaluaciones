from app import app, classify
app.testing=True
p=dict(active=True, consent_at=True,study_group=None,test_order="AB")
r=dict(prof=True,negatives=2,tested=True,graded=20,total=23)
assert classify(p,r)["apt"]
assert all(classify(p,dict(r,total=i))["assignable"] for i in (0,23,24,40))

assert not classify(p,dict(r,graded=19))["assignable"]
print("OK")
