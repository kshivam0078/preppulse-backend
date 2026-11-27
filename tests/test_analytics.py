import pandas as pd
from backend.analytics import validate_assessments,kpis
def test_valid():
 d=pd.DataFrame([dict(student_id="S1",test_date="2026-01-01",exam="JEE",subject="Physics",topic="Motion",score=15,max_score=20)])
 c,e=validate_assessments(d); assert not e and c.iloc[0].percentage==75 and kpis(c)["students"]==1
def test_bad_score():
 d=pd.DataFrame([dict(student_id="S1",test_date="2026-01-01",exam="JEE",subject="Physics",topic="Motion",score=25,max_score=20)])
 c,e=validate_assessments(d); assert c.empty and e
