# import uuid
# import os
# import csv
# from datetime import datetime
# from fastapi import FastAPI, BackgroundTasks, HTTPException, Response
# from fastapi.middleware.gzip import GZipMiddleware
# from fastapi.responses import FileResponse
# import psycopg2

# app = FastAPI()

# # Gzip compression for efficient downloads
# app.add_middleware(GZipMiddleware, minimum_size=1000)

# # In-memory store for job tracking
# jobs = {}

# def get_db_connection():
#     return psycopg2.connect(os.getenv("DATABASE_URL"))

# # --- THE BACKGROUND WORKER ---
# def perform_export(export_id: str, columns: list, filters: dict, delimiter: str, quotechar: str):
#     jobs[export_id]["status"] = "processing"
#     file_path = f"{os.getenv('EXPORT_STORAGE_PATH')}/export_{export_id}.csv"
    
#     try:
#         conn = get_db_connection()
#         # SERVER-SIDE CURSOR: Crucial for staying under 150MB RAM
#         cursor = conn.cursor(name=f"cursor_{export_id}")
        
#         col_string = ", ".join(columns)
#         query = f"SELECT {col_string} FROM users WHERE 1=1"
        
#         # Apply Filters
#         if filters.get("country_code"):
#             query += f" AND country_code = '{filters['country_code']}'"
#         if filters.get("subscription_tier"):
#             query += f" AND subscription_tier = '{filters['subscription_tier']}'"
#         if filters.get("min_ltv"):
#             query += f" AND lifetime_value >= {filters['min_ltv']}"
            
#         cursor.execute(query)
        
#         with open(file_path, 'w', newline='') as f:
#             writer = csv.writer(f, delimiter=delimiter, quotechar=quotechar)
#             writer.writerow(columns) # Header
            
#             count = 0
#             # Check status inside loop to allow for Cancellation
#             while jobs.get(export_id) and jobs[export_id]["status"] == "processing":
#                 rows = cursor.fetchmany(1000)
#                 if not rows:
#                     break
#                 writer.writerows(rows)
                
#                 count += len(rows)
#                 jobs[export_id]["progress"]["processedRows"] = count
#                 # Calculate percentage based on the 10M seed
#                 jobs[export_id]["progress"]["percentage"] = round((count / 10000000) * 100, 2)

#         # Only set to completed if it wasn't cancelled mid-way
#         if jobs.get(export_id) and jobs[export_id]["status"] == "processing":
#             jobs[export_id]["status"] = "completed"
#             jobs[export_id]["completedAt"] = datetime.now().isoformat()
        
#         cursor.close()
#         conn.close()
        
#     except Exception as e:
#         if export_id in jobs:
#             jobs[export_id]["status"] = "failed"
#             jobs[export_id]["error"] = str(e)

# # --- ENDPOINTS ---

# @app.get("/health")
# def health_check():
#     return {"status": "ok"}

# @app.post("/exports/csv", status_code=202)
# def initiate_export(
#     background_tasks: BackgroundTasks, 
#     country_code: str = None,
#     subscription_tier: str = None,
#     min_ltv: float = None,
#     columns: str = "id,name,email,signup_date,country_code,subscription_tier,lifetime_value",
#     delimiter: str = ",",
#     quoteChar: str = '"'
# ):
#     export_id = str(uuid.uuid4())
#     col_list = [c.strip() for c in columns.split(",")]
    
#     jobs[export_id] = {
#         "exportId": export_id,
#         "status": "pending",
#         "progress": {"totalRows": 10000000, "processedRows": 0, "percentage": 0},
#         "error": None,
#         "createdAt": datetime.now().isoformat(),
#         "completedAt": None
#     }
    
#     filters = {"country_code": country_code, "subscription_tier": subscription_tier, "min_ltv": min_ltv}
#     background_tasks.add_task(perform_export, export_id, col_list, filters, delimiter, quoteChar)
    
#     return {"exportId": export_id, "status": "pending"}

# @app.get("/exports/{export_id}/status")
# def get_status(export_id: str):
#     if export_id not in jobs:
#         raise HTTPException(status_code=404, detail="Export not found")
#     return jobs[export_id]

# @app.get("/exports/{export_id}/download")
# def download_export(export_id: str):
#     if export_id not in jobs or jobs[export_id]["status"] != "completed":
#         raise HTTPException(status_code=404, detail="File not ready or job failed")
    
#     file_path = f"{os.getenv('EXPORT_STORAGE_PATH')}/export_{export_id}.csv"
#     return FileResponse(path=file_path, filename=f"export_{export_id}.csv", media_type="text/csv")

# @app.delete("/exports/{export_id}", status_code=204)
# def cancel_export(export_id: str):
#     if export_id not in jobs:
#         raise HTTPException(status_code=404, detail="Export not found")
    
#     jobs[export_id]["status"] = "cancelled"
#     file_path = f"{os.getenv('EXPORT_STORAGE_PATH')}/export_{export_id}.csv"
    
#     if os.path.exists(file_path):
#         os.remove(file_path)
        
#     return Response(status_code=204)

import uuid
import os
import csv
from datetime import datetime
from fastapi import FastAPI, BackgroundTasks, HTTPException, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
import psycopg2
from psycopg2 import sql

app = FastAPI()
app.add_middleware(GZipMiddleware, minimum_size=1000)

# In-memory job store (acceptable for this assignment)
jobs = {}

EXPORT_PATH = os.getenv("EXPORT_STORAGE_PATH", "./exports")

def get_db_connection():
    return psycopg2.connect(os.getenv("DATABASE_URL"))

# --------------------------------------------
# BACKGROUND EXPORT WORKER
# --------------------------------------------
def perform_export(export_id: str, columns: list, filters: dict, delimiter: str, quotechar: str):
    file_path = os.path.join(EXPORT_PATH, f"export_{export_id}.csv")
    os.makedirs(EXPORT_PATH, exist_ok=True)

    try:
        jobs[export_id]["status"] = "processing"

        conn = get_db_connection()

        # Build WHERE clause safely
        where_clauses = []
        params = []

        if filters.get("country_code"):
            where_clauses.append("country_code = %s")
            params.append(filters["country_code"])

        if filters.get("subscription_tier"):
            where_clauses.append("subscription_tier = %s")
            params.append(filters["subscription_tier"])

        if filters.get("min_ltv") is not None:
            where_clauses.append("lifetime_value >= %s")
            params.append(filters["min_ltv"])

        where_sql = ""
        if where_clauses:
            where_sql = "WHERE " + " AND ".join(where_clauses)

        # 1️⃣ Get total row count dynamically
        count_query = f"SELECT COUNT(*) FROM users {where_sql}"
        with conn.cursor() as count_cursor:
            count_cursor.execute(count_query, params)
            total_rows = count_cursor.fetchone()[0]

        jobs[export_id]["progress"]["totalRows"] = total_rows

        # 2️⃣ Server-side cursor for streaming
        cursor = conn.cursor(name=f"cursor_{export_id}")

        # Safe column selection
        col_identifiers = [sql.Identifier(col) for col in columns]
        select_query = sql.SQL("SELECT {} FROM users {}").format(
            sql.SQL(", ").join(col_identifiers),
            sql.SQL(where_sql)
        )

        cursor.execute(select_query, params)

        with open(file_path, "w", newline="") as f:
            writer = csv.writer(f, delimiter=delimiter, quotechar=quotechar)
            writer.writerow(columns)

            processed = 0

            while jobs.get(export_id) and jobs[export_id]["status"] == "processing":
                rows = cursor.fetchmany(1000)
                if not rows:
                    break

                writer.writerows(rows)
                processed += len(rows)

                jobs[export_id]["progress"]["processedRows"] = processed

                if total_rows > 0:
                    percentage = round((processed / total_rows) * 100, 2)
                else:
                    percentage = 100

                jobs[export_id]["progress"]["percentage"] = percentage

        cursor.close()
        conn.close()

        if jobs.get(export_id) and jobs[export_id]["status"] == "processing":
            jobs[export_id]["status"] = "completed"
            jobs[export_id]["completedAt"] = datetime.utcnow().isoformat()

    except Exception as e:
        if export_id in jobs:
            jobs[export_id]["status"] = "failed"
            jobs[export_id]["error"] = str(e)

        # Cleanup partial file
        if os.path.exists(file_path):
            os.remove(file_path)

# --------------------------------------------
# HEALTH ENDPOINT (Required for Docker)
# --------------------------------------------
@app.get("/health")
def health_check():
    return {"status": "ok"}

# --------------------------------------------
# INITIATE EXPORT
# --------------------------------------------
@app.post("/exports/csv", status_code=202)
def initiate_export(
    background_tasks: BackgroundTasks,
    country_code: str = None,
    subscription_tier: str = None,
    min_ltv: float = None,
    columns: str = "id,name,email,signup_date,country_code,subscription_tier,lifetime_value",
    delimiter: str = ",",
    quoteChar: str = '"'
):
    export_id = str(uuid.uuid4())
    col_list = [c.strip() for c in columns.split(",")]

    jobs[export_id] = {
        "exportId": export_id,
        "status": "pending",
        "progress": {
            "totalRows": 0,
            "processedRows": 0,
            "percentage": 0
        },
        "error": None,
        "createdAt": datetime.utcnow().isoformat(),
        "completedAt": None
    }

    filters = {
        "country_code": country_code,
        "subscription_tier": subscription_tier,
        "min_ltv": min_ltv
    }

    background_tasks.add_task(
        perform_export,
        export_id,
        col_list,
        filters,
        delimiter,
        quoteChar
    )

    return {"exportId": export_id, "status": "pending"}

# --------------------------------------------
# CHECK STATUS
# --------------------------------------------
@app.get("/exports/{export_id}/status")
def get_status(export_id: str):
    if export_id not in jobs:
        raise HTTPException(status_code=404, detail="Export not found")
    return jobs[export_id]

# --------------------------------------------
# DOWNLOAD FILE
# --------------------------------------------
@app.get("/exports/{export_id}/download")
def download_export(export_id: str):
    if export_id not in jobs:
        raise HTTPException(status_code=404, detail="Export not found")

    if jobs[export_id]["status"] != "completed":
        raise HTTPException(status_code=400, detail="Export not completed")

    file_path = os.path.join(EXPORT_PATH, f"export_{export_id}.csv")

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")

    return FileResponse(
        path=file_path,
        filename=f"export_{export_id}.csv",
        media_type="text/csv"
    )

# --------------------------------------------
# CANCEL EXPORT
# --------------------------------------------
@app.delete("/exports/{export_id}", status_code=204)
def cancel_export(export_id: str):
    if export_id not in jobs:
        raise HTTPException(status_code=404, detail="Export not found")

    jobs[export_id]["status"] = "cancelled"

    file_path = os.path.join(EXPORT_PATH, f"export_{export_id}.csv")

    if os.path.exists(file_path):
        os.remove(file_path)

    return Response(status_code=204)