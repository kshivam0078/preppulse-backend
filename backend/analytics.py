import pandas as pd
REQUIRED=["student_id","test_date","exam","subject","topic","score","max_score"]
def validate_assessments(df):
    missing=[c for c in REQUIRED if c not in df.columns]
    if missing: return pd.DataFrame(),[f"Missing required columns: {', '.join(missing)}"]
    out=df.copy(); errors=[]
    out["test_date"]=pd.to_datetime(out["test_date"],errors="coerce")
    for c in ["score","max_score"]: out[c]=pd.to_numeric(out[c],errors="coerce")
    if out["student_id"].isna().any(): errors.append("Blank student_id found.")
    if out["test_date"].isna().any(): errors.append("Invalid test_date found.")
    if out[["score","max_score"]].isna().any().any(): errors.append("Non-numeric score/max_score found.")
    if (out["max_score"]<=0).any(): errors.append("max_score must be greater than zero.")
    if ((out["score"]<0)|(out["score"]>out["max_score"])).any(): errors.append("score must be between zero and max_score.")
    if errors: return pd.DataFrame(),errors
    out["percentage"]=(out["score"]/out["max_score"]*100).round(2)
    return out,[]
def kpis(df):
    if df.empty: return {"records":0,"students":0,"avg_percentage":0.0,"subjects":0}
    return {"records":int(len(df)),"students":int(df.student_id.nunique()),"avg_percentage":round(float(df.percentage.mean()),2),"subjects":int(df.subject.nunique())}
def subject_summary(df):
    return df.groupby("subject",as_index=False).agg(avg_percentage=("percentage","mean"),attempts=("percentage","size")).assign(avg_percentage=lambda x:x.avg_percentage.round(2)).sort_values("avg_percentage") if not df.empty else pd.DataFrame()
def weak_topics(df,threshold=60):
    if df.empty:return pd.DataFrame()
    r=df.groupby(["subject","topic"],as_index=False).agg(avg_percentage=("percentage","mean"),attempts=("percentage","size"))
    r["avg_percentage"]=r.avg_percentage.round(2)
    return r[r.avg_percentage<threshold].sort_values("avg_percentage")
def trend_summary(df):
    return df.groupby("test_date",as_index=False).agg(avg_percentage=("percentage","mean")).sort_values("test_date") if not df.empty else pd.DataFrame()
