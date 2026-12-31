"""History records are always linked to one immutable dataset version."""
from datetime import date, datetime, time
import gzip
import json
import pandas as pd

from .database import Database, StorageError, now, uid
from .datasets import read_table


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",",":"))


def one(db, sql, params):
    row = db.execute(sql, params).fetchone()
    if row is None:
        raise StorageError("That saved record is unavailable. Refresh History.",404)
    return row


def snapshot(frame):
    def typed(v):
        if pd.isna(v):
            return None
        if isinstance(v,(datetime,date,time)):
            return {"type":type(v).__name__, "iso":v.isoformat()}
        if hasattr(v,"item"):
            return v.item()
        return v if isinstance(v,(str,int,float,bool)) else str(v)

    # JSON contains only cell values. No executable deserialization.
    rows = ([typed(v) for v in row] for row in frame.itertuples(index=False,name=None))
    from io import BytesIO
    buffer = BytesIO()
    with gzip.GzipFile(fileobj=buffer,mode="wb",mtime=0,compresslevel=3) as stream:
        for row in rows:
            stream.write(encode(row).encode()+b"\n")
    return buffer.getvalue()


def decode_snapshot(content, columns):
    from io import BytesIO
    def typed(obj):
        return {"datetime":datetime,"Timestamp":datetime,"date":date,"time":time}[obj["type"]].fromisoformat(obj["iso"])
    with gzip.GzipFile(fileobj=BytesIO(content)) as stream:
        return pd.DataFrame((json.loads(line,object_hook=typed) for line in stream),columns=columns,dtype=object)


JOIN = """SELECT a.id,a.version_id,a.category,a.title,a.created,v.dataset_id,
 v.number,d.name FROM activities a JOIN dataset_versions v ON v.id=a.version_id
 JOIN datasets d ON d.id=v.dataset_id """
VERSION = """SELECT v.*,d.name,d.extension,d.bytes,first.id AS original_id,first.path AS original_path
 FROM dataset_versions v JOIN datasets d ON d.id=v.dataset_id
 JOIN dataset_versions first ON first.dataset_id=d.id AND first.number=1 WHERE v.id=?"""


def activity(db, version, category, title, key=None):
    key = key or uid()
    db.execute("INSERT INTO activities VALUES(?,?,?,?,?)",(key,version,category,title,now()))
    return key


class History(Database):
    def upload(self,name,extension,data,counts):
        stats = encode(counts)
        with self.transaction(True) as db:
            path = self.put("datasets",data)
            match = db.execute("SELECT id FROM datasets WHERE digest=? AND extension=? AND name=?",
                               (path,extension,name)).fetchone()
            if match:
                version = one(db,"SELECT id FROM dataset_versions WHERE dataset_id=? AND number=1",(match[0],))[0]
            else:
                dataset, version = uid(), uid()
                db.execute("INSERT INTO datasets VALUES(?,?,?,?,?,?)",(dataset,name,extension,len(data),path,now()))
                db.execute("INSERT INTO dataset_versions VALUES(?,?,?,?,?,?,?)",
                           (version,dataset,None,1,path,stats,now()))
                activity(db,version,"upload",name,version)
            return dict(one(db,VERSION,(version,)))

    def cleaned(self,parent,frame,details):
        saved = snapshot(frame)
        with self.transaction(True) as db:
            path = self.put("datasets",saved)
            old = one(db,VERSION,(parent,))
            number = db.execute("SELECT max(number)+1 FROM dataset_versions WHERE dataset_id=?",
                                (old["dataset_id"],)).fetchone()[0]
            key = uid()
            db.execute("INSERT INTO dataset_versions VALUES(?,?,?,?,?,?,?)",
                       (key,old["dataset_id"],parent,number,path,encode(details["after"]),now()))
            activity(db,key,"cleaning",f"Cleaning · {details['affected_records']} affected rows",key)
            db.execute("INSERT INTO cleaning_operations VALUES(?,?)",(key,encode(details)))
            return dict(one(db,VERSION,(key,)))

    def restore(self,key):
        with self.transaction() as db:
            v = dict(one(db,VERSION,(key,)))
            raw = self.read("datasets",v["original_path"])
            cleaned = self.read("datasets",v["path"]) if v["parent"] else None
            depth = db.execute("""WITH RECURSIVE chain(id,parent) AS (
                SELECT id,parent FROM dataset_versions WHERE id=? UNION ALL
                SELECT v.id,v.parent FROM dataset_versions v JOIN chain c ON v.id=c.parent)
                SELECT count(*)-1 FROM chain""",(key,)).fetchone()[0]
            change = db.execute("SELECT details FROM cleaning_operations WHERE id=?",(key,)).fetchone()
            latest = db.execute("""SELECT a.id,m.config,m.results FROM activities a JOIN ml_results m ON m.id=a.id
                WHERE version_id=? ORDER BY created DESC LIMIT 1""",(key,)).fetchone()
            chart = db.execute("""SELECT config,results FROM activities a JOIN analytics_results r ON a.id=r.id
                WHERE version_id=? ORDER BY created DESC LIMIT 1""",(key,)).fetchone()
        original = read_table(raw,v["extension"])
        frame = decode_snapshot(cleaned,original.columns) if cleaned is not None else original
        return (v,original,frame,depth,json.loads(change[0]) if change else None,
                (latest[0],json.loads(latest[1]),json.loads(latest[2])) if latest else None,
                dict(config=json.loads(chart[0]),points=json.loads(chart[1])) if chart else None)

    def saved_chart(self,version,config):
        # Dataset versions are immutable. Match every chart setting, including both axes.
        with self.transaction() as db:
            row = db.execute("""SELECT r.results FROM activities a JOIN analytics_results r ON r.id=a.id
                WHERE a.version_id=? AND a.category='analytics' AND r.config=? LIMIT 1""",
                (version,encode(config))).fetchone()
            return json.loads(row[0]) if row else None

    def analysis(self,version,config,points):
        spec = encode(config)
        with self.transaction(True) as db:
            existing = db.execute("""SELECT a.id FROM activities a JOIN analytics_results r ON r.id=a.id
                WHERE version_id=? AND config=?""",(version,spec)).fetchone()
            if existing:
                return
            title = config["kind"].title()+" · "+config["x"][:100]
            key = activity(db,version,"analytics",title)
            db.execute("INSERT INTO analytics_results VALUES(?,?,?)",(key,spec,encode(points)))

    def model(self,version,config,report,label):
        algorithm = config["algorithm"]
        task = {"linear":"Regression","forest_reg":"Regression","forest_class":"Classification",
                "kmeans":"Clustering","isolation":"Anomaly detection"}[algorithm]
        settings = {"problem":task,"seed":42}
        if config["target"]:
            settings["test_fraction"] = .2
        if algorithm.startswith("forest"):
            settings.update(trees=60,max_depth=10)
        elif algorithm == "isolation":
            settings["trees"] = 80
        elif algorithm == "kmeans":
            settings["initializations"] = 10
        with self.transaction(True) as db:
            key = activity(db,version,"ml",label)
            db.execute("INSERT INTO ml_results VALUES(?,?,?)",(key,encode({**config,**settings}),encode(report)))
            return key

    def prediction(self,model,inputs,result):
        with self.transaction(True) as db:
            db.execute("INSERT INTO predictions VALUES(?,?,?,?)",
                       (uid(),model,encode(dict(inputs=inputs,**result)),now()))

    def exchange(self,version,key,question,response):
        with self.transaction(True) as db:
            if not key:
                key = activity(db,version,"assistant",question.strip()[:90])
                db.execute("INSERT INTO conversations VALUES(?,?)",(key,now()))
            else:
                one(db,"SELECT id FROM activities WHERE id=? AND version_id=? AND category='assistant'",(key,version))
                db.execute("UPDATE activities SET created=? WHERE id=?",(now(),key))
            position = db.execute("SELECT coalesce(max(position),0) FROM messages WHERE conversation_id=?",(key,)).fetchone()[0]
            for role,body in [("user",{"answer":question}),("assistant",response)]:
                position += 1
                db.execute("INSERT INTO messages VALUES(?,?,?,?,?,?)",(uid(),key,position,role,encode(body),now()))
            return key

    def conversation(self,key,page):
        with self.transaction() as db:
            item = dict(one(db,JOIN+"WHERE a.id=? AND category='assistant'",(key,)))
            rows = db.execute("""SELECT role,body,created FROM messages WHERE conversation_id=?
                ORDER BY position DESC LIMIT 41 OFFSET ?""",(key,(page-1)*40)).fetchall()
            item["messages"] = [dict(role=r[0],created=r[2],**json.loads(r[1])) for r in reversed(rows[:40])]
            item["older"] = len(rows)>40
            return item

    def rename(self,key,title):
        with self.transaction(True) as db:
            if not db.execute("UPDATE activities SET title=? WHERE id=? AND category='assistant'",(title,key)).rowcount:
                raise StorageError("Conversation unavailable.",404)

    def report(self,version,config,content):
        with self.transaction(True) as db:
            path = self.put("reports",content)
            key = activity(db,version,"reports",config.title+" · "+config.format.upper())
            db.execute("INSERT INTO reports VALUES(?,?,?,?,?)",(key,config.format,config.model_dump_json(),path,len(content)))
            return key

    def download(self,key):
        with self.transaction() as db:
            row = one(db,"SELECT format,path FROM reports WHERE id=?",(key,))
            return row[0],self.read("reports",row[1])

    def listing(self,q,category,start,end,page):
        conditions, params = [], []
        if q:
            conditions.append("(instr(lower(a.title),lower(?)) OR instr(lower(d.name),lower(?)))")
            params.extend([q,q])
        if category:
            conditions.append("a.category=?")
            params.append(category)
        if start:
            conditions.append("a.created>=?")
            params.append(start.isoformat())
        if end:
            conditions.append("a.created<=?")
            params.append(end.isoformat()+"T23:59:59.999999+00:00")
        sql = JOIN+(" WHERE "+" AND ".join(conditions) if conditions else "")
        with self.transaction() as db:
            counts = dict(db.execute("SELECT category,count(*) FROM activities GROUP BY category"))
            total = db.execute("SELECT count(*) FROM ("+sql+")",params).fetchone()[0]
            rows = db.execute(sql+" ORDER BY a.created DESC,a.id LIMIT 12 OFFSET ?",[*params,(page-1)*12])
            return dict(items=[dict(r) for r in rows],counts=counts,total=total,page=page)

    def detail(self,key):
        with self.transaction() as db:
            item = dict(one(db,JOIN+"WHERE a.id=?",(key,)))
            version = one(db,VERSION,(item["version_id"],))
            item.update(stats=json.loads(version["stats"]),upload_bytes=version["bytes"],parent=version["parent"],
                        uploaded=one(db,"SELECT created FROM datasets WHERE id=?",(item["dataset_id"],))[0])
            kind = item["category"]
            if kind == "cleaning":
                item["changes"] = json.loads(one(db,"SELECT details FROM cleaning_operations WHERE id=?",(key,))[0])
            elif kind == "analytics":
                config,points = one(db,"SELECT config,results FROM analytics_results WHERE id=?",(key,))
                item.update(config=json.loads(config),points=json.loads(points))
            elif kind == "ml":
                config,results = one(db,"SELECT config,results FROM ml_results WHERE id=?",(key,))
                item.update(config=json.loads(config),report=json.loads(results))
                item["predictions"] = [json.loads(r[0]) for r in db.execute(
                    "SELECT result FROM predictions WHERE model_id=? ORDER BY created DESC LIMIT 20",(key,))]
            elif kind == "reports":
                config,size = one(db,"SELECT config,bytes FROM reports WHERE id=?",(key,))
                item.update(config=json.loads(config),bytes=size)
            return item

    def delete(self,key):
        with self.transaction(True) as db:
            info = one(db,JOIN+"WHERE a.id=?",(key,))
            category = info["category"]
            files, versions = [], []
            if category in {"upload","cleaning"}:
                if category == "cleaning" and db.execute(
                        "SELECT 1 FROM dataset_versions WHERE parent=? LIMIT 1",(key,)).fetchone():
                    raise StorageError("This version has later versions. Remove descendants first or keep it.")
                rows = db.execute("SELECT id,path FROM dataset_versions WHERE dataset_id=? AND (? OR id=?)",
                                  (info["dataset_id"],category=="upload",key)).fetchall()
                versions = [r[0] for r in rows]
                files = [("datasets",r[1]) for r in rows]
                files.extend(("reports",r[0]) for r in db.execute(
                    """SELECT r.path FROM reports r JOIN activities a ON r.id=a.id
                    JOIN dataset_versions v ON v.id=a.version_id WHERE v.dataset_id=? AND (? OR v.id=?)""",
                    (info["dataset_id"],category=="upload",key)))
                if category == "upload":
                    db.execute("DELETE FROM datasets WHERE id=?",(info["dataset_id"],))
                else:
                    db.execute("DELETE FROM dataset_versions WHERE id=?",(key,))
            else:
                if category == "reports":
                    files.append(("reports",one(db,"SELECT path FROM reports WHERE id=?",(key,))[0]))
                db.execute("DELETE FROM activities WHERE id=?",(key,))
            for folder,path in set(files):
                query = ("SELECT 1 FROM dataset_versions WHERE path=? LIMIT 1" if folder=="datasets"
                         else "SELECT 1 FROM reports WHERE path=? LIMIT 1")
                if not db.execute(query,(path,)).fetchone():
                    self.removals.append(self.managed(folder,path))
            return versions

    def storage(self):
        with self.transaction() as db:
            result = {"database":self.path.stat().st_size,
                      "activities":db.execute("SELECT count(*) FROM activities").fetchone()[0]}
            result["records"] = db.execute("""SELECT
                (SELECT count(*) FROM datasets) + (SELECT count(*) FROM dataset_versions)
                + (SELECT count(*) FROM cleaning_operations) + (SELECT count(*) FROM analytics_results)
                + (SELECT count(*) FROM ml_results) + (SELECT count(*) FROM predictions)
                + (SELECT count(*) FROM conversations) + (SELECT count(*) FROM messages)
                + (SELECT count(*) FROM reports) + (SELECT count(*) FROM activities)
                + (SELECT count(*) FROM preferences)""").fetchone()[0]
            for folder in ("datasets","reports"):
                result[folder] = sum(p.stat().st_size for p in (self.root/folder).iterdir()
                                     if not p.is_symlink() and p.is_file())
            result["theme"] = dict(db.execute("SELECT key,value FROM preferences")).get("theme")
            return result

    def theme(self,value):
        with self.transaction(True) as db:
            db.execute("""INSERT INTO preferences VALUES('theme',?,?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated=excluded.updated""",(value,now()))
