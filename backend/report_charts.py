"""Small, bounded chart plans. Matplotlib never evaluates label markup."""
from io import BytesIO
import warnings

import os
from pathlib import Path
import pandas as pd

# Keep the font index in the project's ignored cache, never alongside reports.
os.environ.setdefault("MPLCONFIGDIR", str(Path(__file__).parent / "__pycache__" / "mpl"))


def plans(a):
    numeric = a["numeric"]
    for name, counts in sorted(a["categories"],key=lambda item:len(item[1])):
        if 2 <= len(counts) <= 50:
            top = counts.head(8)
            yield ("bar",f"{name} | Leading categories by count",top)
            if len(counts) <= 5:
                yield ("pie",f"{name} | Share of non-missing values",counts)
            break
    missing = pd.Series({c:n for c,_,_,n in a["columns"] if n})
    if len(missing):
        yield ("missing","Missing cells | Up to eight most affected columns",missing.nlargest(8))
    if numeric.empty:
        return
    col = next((c for c in numeric if numeric[c].nunique()>1),numeric.columns[0])
    values = numeric[col].dropna()
    if values.nunique() > 1:
        yield ("histogram",f"{col} | Frequency by interval",values)
    if a["pairs"]:
        x,y,_,n = a["pairs"][0]
        pair = numeric[[x,y]].dropna()
        note = ""
        if n > 1000:
            pair = pair.sample(1000,random_state=42)
            note = " (sample of 1,000)"
        yield ("scatter",f"{y} versus {x}"+note,pair)
        yield ("heatmap","Pearson correlations | Blank cells are unavailable",a["corr"].iloc[:8,:8])
    for name,dates in a["dates"].items():
        daily = values.groupby(dates.dt.floor("D")).mean().sort_index()
        if 2 <= len(daily) <= 3650:
            yield ("line",f"Daily mean of {col} by {name} (UTC)",daily)
            break


def regression(report):
    values = pd.DataFrame(report["rows"], columns=report["columns"])[["Actual","Predicted"]]
    return ("prediction","Actual versus predicted | Dashed line shows exact agreement",values)


def short(text, limit=22):
    text = " ".join(str(text).split())
    return text if len(text)<=limit else text[:limit-3]+"..."


def render(plan):
    from matplotlib import rc_context
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    kind, _, data = plan
    with rc_context({"text.parse_math":False, "text.usetex":False, "font.size":9,
                     "axes.spines.top":False,"axes.spines.right":False,
                     "axes.edgecolor":"#c3d4df","text.color":"#15344a"}), warnings.catch_warnings():
        warnings.filterwarnings("ignore",message="Glyph .* missing.*")
        fig = Figure(figsize=(7.2,6 if kind=="confusion" else 3.25),dpi=140,layout="constrained")
        FigureCanvasAgg(fig)
        ax = fig.subplots()
        teal = "#087f82"
        try:
            if kind in {"bar","missing"}:
                ax.barh(range(len(data)), data.values, color=teal)
                ax.set_yticks(range(len(data)), [short(x) for x in data.index])
                ax.invert_yaxis()
                ax.set_xlabel("Count")
            elif kind == "pie":
                wedges, _, _ = ax.pie(data.values, autopct="%1.0f%%",startangle=90,
                                      colors=["#159793","#68cbd4","#89a9da","#efb863","#b29fdb"])
                ax.legend(wedges,[short(x) for x in data.index],loc="center left",bbox_to_anchor=(1,.5))
            elif kind == "histogram":
                ax.hist(data.values,bins=min(24,max(2,int(len(data)**.5))),color=teal,edgecolor="white")
                ax.set_ylabel("Count")
            elif kind in {"scatter","prediction"}:
                ax.scatter(data.iloc[:,0],data.iloc[:,1],s=14,color=teal,alpha=.65)
                ax.set(xlabel=short(data.columns[0],46),ylabel=short(data.columns[1],32))
                if kind == "prediction":
                    bounds = [data.min().min(),data.max().max()]
                    ax.plot(bounds,bounds,"--",color="#d77c30")
            elif kind == "confusion":
                ax.imshow(data,cmap="Blues",vmin=0)
                labels = [short(x,12) for x in data.columns]
                ax.set_xticks(range(len(labels)),labels,rotation=60,ha="right",fontsize=7)
                ax.set_yticks(range(len(labels)),labels,fontsize=7)
                half = data.to_numpy().max()/2
                for i,row in enumerate(data.to_numpy()):
                    for j,value in enumerate(row):
                        ax.text(j,i,str(value),ha="center",va="center",fontsize=7,
                                color="white" if value>half else "#102A43")
            elif kind == "heatmap":
                image = ax.imshow(data,cmap="RdBu",vmin=-1,vmax=1,aspect="auto")
                labels = [short(x,12) for x in data.columns]
                ax.set_xticks(range(len(labels)),labels,rotation=30,ha="right")
                ax.set_yticks(range(len(labels)),labels)
                fig.colorbar(image,ax=ax)
            else:
                ax.plot(data.index,data.values,color=teal,marker="o" if len(data)<30 else None)
                ax.tick_params(axis="x",labelrotation=25)
            stream = BytesIO()
            fig.savefig(stream,format="png")
            stream.seek(0)
            return stream
        finally:
            # Direct Agg figures never enter pyplot's global figure registry.
            fig.clear()
