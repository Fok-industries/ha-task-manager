import os
import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from uuid import UUID

app = FastAPI(title='HA Task Manager')

class Task(BaseModel):
    id: UUID
    title: str = Field(min_length=1, max_length=200)

class Update(BaseModel):
    done: bool

def query(sql, params=(), fetch=True):
    try:
        with psycopg.connect(os.environ['DATABASE_URL'], connect_timeout=3, row_factory=dict_row, options='-c statement_timeout=5000') as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT to_regclass('public.tasks') AS tbl")
                if cur.fetchone()['tbl'] is None:
                    cur.execute('CREATE TABLE IF NOT EXISTS tasks (id uuid PRIMARY KEY, title text NOT NULL, done boolean NOT NULL DEFAULT false)')
                cur.execute(sql, params)
                return cur.fetchall() if fetch else None
    except psycopg.Error as exc:
        raise HTTPException(503, 'Database unavailable; retry after failover') from exc

@app.get('/api/status')
def status():
    return query('SELECT inet_server_addr()::text AS server, pg_is_in_recovery() AS replica')[0]

@app.get('/api/tasks')
def tasks():
    return query('SELECT * FROM tasks ORDER BY title, id')

@app.post('/api/tasks')
def create(task: Task):
    return query('INSERT INTO tasks(id,title) VALUES (%s,%s) ON CONFLICT(id) DO NOTHING RETURNING *', (task.id,task.title))

@app.patch('/api/tasks/{task_id}')
def update(task_id: UUID, task: Update):
    return query('UPDATE tasks SET done=%s WHERE id=%s RETURNING *',(task.done,task_id))

@app.delete('/api/tasks/{task_id}')
def delete(task_id: UUID):
    query('DELETE FROM tasks WHERE id=%s',(task_id,),False)
    return {'ok':True}
