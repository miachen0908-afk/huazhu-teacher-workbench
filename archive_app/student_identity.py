"""Transactional compatibility migration for identities discovered from coursework."""
import sqlite3


def migrate(database):
    db=sqlite3.connect(database,timeout=20)
    try:
        db.execute('PRAGMA foreign_keys=OFF')
        db.execute('BEGIN IMMEDIATE')
        columns={r[1]:r for r in db.execute('PRAGMA table_info(students)')}
        if columns['number'][3]:
            db.execute('CREATE TABLE students_identity_new(id INTEGER PRIMARY KEY,number TEXT UNIQUE,name TEXT NOT NULL)')
            db.execute('INSERT INTO students_identity_new SELECT id,number,name FROM students')
            db.execute('DROP TABLE students')
            db.execute('ALTER TABLE students_identity_new RENAME TO students')
        enrollment_columns={r[1] for r in db.execute('PRAGMA table_info(enrollments)')}
        if 'identity_status' not in enrollment_columns:
            db.execute("ALTER TABLE enrollments ADD COLUMN identity_status TEXT NOT NULL DEFAULT 'confirmed'")
        db.execute('''CREATE TABLE IF NOT EXISTS student_identity_sources(
            enrollment_id INTEGER NOT NULL REFERENCES enrollments(id),
            task_id INTEGER NOT NULL REFERENCES tasks(id),path TEXT NOT NULL,
            recognized_name TEXT NOT NULL DEFAULT '',recognized_number TEXT,
            PRIMARY KEY(enrollment_id,task_id,path))''')
        violations=db.execute('PRAGMA foreign_key_check').fetchall()
        if violations:raise ValueError('学生身份迁移发现关联异常，已回滚。')
        db.commit()
    except BaseException:
        db.rollback();raise
    finally:db.close()
