import json
import os
from collections import defaultdict

import chromadb
from openai import OpenAI

client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
EMBED_MODEL = "bge-m3"


# Extractor
# returns the export as a python dict
def load_export(path="data/schema_export.json"):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

# Chuncker
def build_chunks(export):

    # collect columns into a dict with key (owner, table) and value list of (column, dtype)
    tables = defaultdict(list)
    for owner, table, column, dtype in export["columns"]:
        tables[(owner, table)].append((column, dtype))
        #tables[("CLINIC", "PATIENTS"): [("NATIONAL_ID", "VARCHAR2(10)"), ("FULL_NAME", "VARCHAR2(200)"),...]
        #---------

    #Collect foreign keys into a dict with key (owner, table) and value list of (column, ref_table, ref_column)
    fks = defaultdict(list)
    for owner, table, column, ref_table, ref_column in export["foreign_keys"]:
        fks[(owner, table)].append((column, ref_table, ref_column))
        #fks[("CLINIC", "APPOINTMENTS"): [("CLINIC_ID", "CLINICS", "CLINIC_ID"), ("DOCTOR_ID", "DOCTORS", "DOCTOR_ID"),...]
        # ---------

    chunks = []
    for (owner, table), cols in tables.items():
        lines = [f"SCHEMA: {owner}", f"TABLE: {table}",
                 "COLUMNS: " + ", ".join(f"{column} {dtype}" for column, dtype in cols)]
        # ["SCHEMA: CLINIC", "TABLE: PATIENTS", "COLUMNS: NATIONAL_ID VARCHAR2(10), FULL_NAME VARCHAR2(200),..."]
        # ----------

        if fks[(owner, table)]:
            lines.append("FOREIGN KEYS: " + ", ".join(
                f"{column} -> {ref_table}.{ref_column}" for column, ref_table, ref_column in fks[(owner, table)]))
            # add to lines: "FOREIGN KEYS: CLINIC_ID -> CLINICS.CLINIC_ID, DOCTOR_ID -> DOCTORS.DOCTOR_ID,..."
            # ----------
            #["SCHEMA: CLINIC", "TABLE: APPOINTMENTS",
            # "COLUMNS: APPT_ID NUMBER, PATIENT_ID NUMBER, DOCTOR_ID NUMBER,...", 
            # "FOREIGN KEYS: CLINIC_ID -> CLINICS.CLINIC_ID, DOCTOR_ID -> DOCTORS.DOCTOR_ID,..."]
            # ----------

        chunks.append({"id": f"{owner}.{table}", "owner": owner,
                       "type": "table", "text": "\n".join(lines)})
        # {"id": "CLINIC.PATIENTS"
        # , "owner": "CLINIC",
        # "type": "table", 
        # "text": "SCHEMA: CLINIC\nTABLE: PATIENTS\nCOLUMNS: NATIONAL_ID VARCHAR2(10), FULL_NAME VARCHAR2(200),..."}

    for owner, name, obj_type, source in export["sources"]:
        chunks.append({"id": f"{owner}.{name}", "owner": owner,
                       "type": obj_type.lower(), "text": source})
        # { "id": "CLINIC.PKG_APPOINTMENTS",
        # "owner": "CLINIC",
        # "type": "package",
        # "text": "PACKAGE PKG_APPOINTMENTS AS\n  -- Books an appointment ..."}
    return chunks, tables, fks

#Schema + FK Maps 
def build_maps(tables, fks):
    schema_map = {}
    for (owner, table), cols in tables.items():
        column_names = []
        for column, _ in cols:
            column_names.append(column)
        schema_map[f"{owner}.{table}"] = column_names
    # {"CLINIC.PATIENTS": ["NATIONAL_ID", "FULL_NAME", "BIRTH_DATE", "PHONE", "GENDER"],}
    # ----------

    relations = defaultdict(list)
    for (owner, table), links in fks.items():
        for _, ref_table, _ in links:
            relations[f"{owner}.{table}"].append(f"{owner}.{ref_table}")
    # {"CLINIC.APPOINTMENTS": ["CLINIC.CLINICS", "CLINIC.DOCTORS"],}
    # ----------

    return schema_map, dict(relations)


def embed(texts):
    response = client.embeddings.create(model=EMBED_MODEL, input=texts)
    return [item.embedding for item in response.data]


def main():
    export = load_export()
    chunks, tables, fks = build_chunks(export)
    schema_map, relations = build_maps(tables, fks)

    os.makedirs("index", exist_ok=True)
    db = chromadb.PersistentClient(path="index/chroma")
    # create a collection named "schema" if it doesn't exist, or get it if it does
    collection = db.get_or_create_collection("schema")
    collection.upsert(
        ids=[c["id"] for c in chunks],
        documents=[c["text"] for c in chunks],
        metadatas=[{"owner": c["owner"], "type": c["type"]} for c in chunks],
        embeddings=embed([c["text"] for c in chunks]),
    )

    for name, data in [("chunks", chunks), ("schema_map", schema_map), ("relations", relations)]:
        with open(f"index/{name}.json", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"Indexed {len(chunks)} chunks into Chroma, size of first vector: {len(embed(['test'])[0])}")


if __name__ == "__main__":
    main()