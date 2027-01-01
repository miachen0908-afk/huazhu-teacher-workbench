PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS terms (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS courses (
 id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS offerings (
 id INTEGER PRIMARY KEY, term_id INTEGER NOT NULL REFERENCES terms, course_id INTEGER NOT NULL REFERENCES courses,
 department TEXT, teacher TEXT, credits TEXT, hours TEXT, assessment TEXT,
 UNIQUE(term_id, course_id)
);
CREATE TABLE IF NOT EXISTS sections (
 id INTEGER PRIMARY KEY, offering_id INTEGER NOT NULL REFERENCES offerings, code TEXT NOT NULL,
 name TEXT NOT NULL, expected INTEGER, admin_classes TEXT NOT NULL DEFAULT '[]', UNIQUE(offering_id, code)
);
CREATE TABLE IF NOT EXISTS projects (
 id INTEGER PRIMARY KEY, section_id INTEGER NOT NULL UNIQUE REFERENCES sections,
 directory TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS archive_settings (
 id INTEGER PRIMARY KEY CHECK(id=1), directory TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS archive_removed_projects (
 project_id INTEGER PRIMARY KEY REFERENCES projects ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS materials (
 project_id INTEGER NOT NULL REFERENCES projects, number TEXT NOT NULL, title TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT '待准备', note TEXT NOT NULL DEFAULT '', PRIMARY KEY(project_id,number)
);
CREATE TABLE IF NOT EXISTS sources (
 id INTEGER PRIMARY KEY, kind TEXT NOT NULL, offering_id INTEGER REFERENCES offerings, section_id INTEGER REFERENCES sections,
 path TEXT NOT NULL, label TEXT NOT NULL, imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS sources_unique ON sources(kind, COALESCE(offering_id,0), COALESCE(section_id,0), path);
CREATE TABLE IF NOT EXISTS plans (
 course_id INTEGER PRIMARY KEY REFERENCES courses, details TEXT NOT NULL, source TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS tasks (
 id INTEGER PRIMARY KEY, offering_id INTEGER NOT NULL REFERENCES offerings,
 title TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('期末作品','平时作业')),
 mode TEXT NOT NULL CHECK(mode IN ('综合评分','分项评分')),
 rubric TEXT NOT NULL, requirements TEXT NOT NULL DEFAULT '', UNIQUE(offering_id,title)
);
CREATE TABLE IF NOT EXISTS task_documents (
 task_id INTEGER PRIMARY KEY REFERENCES tasks ON DELETE CASCADE,
 source_id INTEGER NOT NULL REFERENCES sources
);
CREATE TABLE IF NOT EXISTS students (
 id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS enrollments (
 id INTEGER PRIMARY KEY, section_id INTEGER NOT NULL REFERENCES sections, student_id INTEGER NOT NULL REFERENCES students,
 admin_class TEXT NOT NULL DEFAULT '', UNIQUE(section_id,student_id)
);
CREATE TABLE IF NOT EXISTS imported_rows (
 source_id INTEGER NOT NULL REFERENCES sources, enrollment_id INTEGER NOT NULL REFERENCES enrollments,
 details TEXT NOT NULL, PRIMARY KEY(source_id,enrollment_id)
);
CREATE TABLE IF NOT EXISTS work_groups (
 id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES tasks, label TEXT NOT NULL,
 identity TEXT NOT NULL, UNIQUE(task_id,identity)
);
CREATE TABLE IF NOT EXISTS group_section_scope (
 group_id INTEGER PRIMARY KEY REFERENCES work_groups ON DELETE CASCADE,
 section_id INTEGER NOT NULL REFERENCES sections
);
CREATE TABLE IF NOT EXISTS group_members (
 group_id INTEGER NOT NULL REFERENCES work_groups, enrollment_id INTEGER NOT NULL REFERENCES enrollments,
 expected INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(group_id,enrollment_id)
);
CREATE INDEX IF NOT EXISTS group_members_enrollment ON group_members(enrollment_id);
CREATE TABLE IF NOT EXISTS work_files (
 id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES tasks, group_id INTEGER REFERENCES work_groups,
 enrollment_id INTEGER REFERENCES enrollments, path TEXT NOT NULL, name TEXT NOT NULL,
 kind TEXT NOT NULL, match TEXT NOT NULL, manual INTEGER NOT NULL DEFAULT 0,
 root TEXT NOT NULL, available INTEGER NOT NULL DEFAULT 1, metadata TEXT NOT NULL DEFAULT '{}', UNIQUE(task_id,path)
);
CREATE TABLE IF NOT EXISTS scores (
 id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES tasks,
 enrollment_id INTEGER REFERENCES enrollments, group_id INTEGER REFERENCES work_groups,
 score REAL NOT NULL, parts TEXT NOT NULL, appraisal TEXT NOT NULL,
 teacher_note TEXT NOT NULL, rubric TEXT NOT NULL, saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CHECK((enrollment_id IS NULL) != (group_id IS NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS scores_person ON scores(task_id,enrollment_id) WHERE enrollment_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS scores_group ON scores(task_id,group_id) WHERE group_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS score_history (
 id INTEGER PRIMARY KEY, score_id INTEGER NOT NULL REFERENCES scores, snapshot TEXT NOT NULL,
 saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS group_issues (
 group_id INTEGER NOT NULL REFERENCES work_groups, identifier TEXT NOT NULL, reason TEXT NOT NULL,
 PRIMARY KEY(group_id,identifier)
);
CREATE TABLE IF NOT EXISTS grade_inputs (
 enrollment_id INTEGER PRIMARY KEY REFERENCES enrollments ON DELETE CASCADE,
 attendance REAL CHECK(attendance BETWEEN 0 AND 100),
 assignments REAL CHECK(assignments BETWEEN 0 AND 100),
 participation REAL CHECK(participation BETWEEN 0 AND 100),
 final REAL CHECK(final BETWEEN 0 AND 100)
);
CREATE TABLE IF NOT EXISTS assignment_summaries (
 enrollment_id INTEGER PRIMARY KEY REFERENCES enrollments ON DELETE CASCADE,
 comment TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS assignment_task_sections (
 task_id INTEGER NOT NULL REFERENCES tasks ON DELETE CASCADE,
 section_id INTEGER NOT NULL REFERENCES sections ON DELETE CASCADE,
 title TEXT NOT NULL,
 PRIMARY KEY(task_id,section_id)
);
CREATE TABLE IF NOT EXISTS assignment_scope_migrated (
 id INTEGER PRIMARY KEY CHECK(id=1)
);
CREATE TABLE IF NOT EXISTS assignment_hidden_students (
 enrollment_id INTEGER PRIMARY KEY REFERENCES enrollments ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS assignment_removed_columns (
 section_id INTEGER NOT NULL REFERENCES sections ON DELETE CASCADE,
 task_id INTEGER NOT NULL REFERENCES tasks ON DELETE CASCADE,
 PRIMARY KEY(section_id,task_id)
);
CREATE TABLE IF NOT EXISTS academic_portal (
 id INTEGER PRIMARY KEY CHECK(id=1), url TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS grade_final_tasks (
 offering_id INTEGER PRIMARY KEY REFERENCES offerings ON DELETE CASCADE,
 task_id INTEGER NOT NULL REFERENCES tasks ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS quality_report_text (
 section_id INTEGER NOT NULL REFERENCES sections ON DELETE CASCADE,
 paragraph TEXT NOT NULL,
 body TEXT NOT NULL,
 PRIMARY KEY(section_id,paragraph)
);
CREATE TABLE IF NOT EXISTS attendance_rules (
 section_id INTEGER PRIMARY KEY REFERENCES sections ON DELETE CASCADE,
 weeks INTEGER NOT NULL CHECK(weeks BETWEEN 8 AND 16),
 max_absences INTEGER NOT NULL CHECK(max_absences BETWEEN 0 AND 16),
 late_penalty REAL NOT NULL CHECK(late_penalty BETWEEN 0 AND 100)
);
CREATE TABLE IF NOT EXISTS attendance_overrides (
 enrollment_id INTEGER NOT NULL REFERENCES enrollments ON DELETE CASCADE,
 date TEXT NOT NULL, label TEXT NOT NULL, occurrence INTEGER NOT NULL CHECK(occurrence > 0),
 status TEXT NOT NULL,
 PRIMARY KEY(enrollment_id,date,label,occurrence)
);
CREATE TABLE IF NOT EXISTS material_documents (
 project_id INTEGER NOT NULL, number TEXT NOT NULL,
 current_path TEXT NOT NULL, template_version TEXT NOT NULL DEFAULT '',
 fields TEXT NOT NULL DEFAULT '{}', checksum TEXT NOT NULL,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(project_id,number),
 FOREIGN KEY(project_id,number) REFERENCES materials(project_id,number)
);
CREATE TABLE IF NOT EXISTS material_versions (
 id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL, number TEXT NOT NULL,
 path TEXT NOT NULL, label TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(project_id,number) REFERENCES materials(project_id,number)
);
CREATE TABLE IF NOT EXISTS course_material_documents (
 offering_id INTEGER NOT NULL REFERENCES offerings, number TEXT NOT NULL,
 directory TEXT NOT NULL, current_path TEXT NOT NULL DEFAULT '', checksum TEXT NOT NULL DEFAULT '',
 template_version TEXT NOT NULL, status TEXT NOT NULL DEFAULT '待准备', note TEXT NOT NULL DEFAULT '',
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(offering_id,number)
);
CREATE TABLE IF NOT EXISTS course_material_versions (
 id INTEGER PRIMARY KEY, offering_id INTEGER NOT NULL, number TEXT NOT NULL,
 path TEXT NOT NULL, label TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(offering_id,number) REFERENCES course_material_documents(offering_id,number)
);
CREATE TABLE IF NOT EXISTS material_autofill (
 project_id INTEGER NOT NULL, number TEXT NOT NULL, checksum TEXT NOT NULL, values_json TEXT NOT NULL,
 PRIMARY KEY(project_id,number),
 FOREIGN KEY(project_id,number) REFERENCES materials(project_id,number)
);
CREATE TABLE IF NOT EXISTS platform_connections (
 platform TEXT PRIMARY KEY, entry_url TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'disconnected',
 account_label TEXT NOT NULL DEFAULT '', last_inspected TEXT, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS platform_browser_preferences (
 platform TEXT PRIMARY KEY REFERENCES platform_connections(platform), mode TEXT NOT NULL DEFAULT 'auto'
 CHECK(mode IN ('auto','chromium','chrome','msedge'))
);
CREATE TABLE IF NOT EXISTS sync_tasks (
 id INTEGER PRIMARY KEY, platform TEXT NOT NULL REFERENCES platform_connections(platform),
 action TEXT NOT NULL, status TEXT NOT NULL, progress INTEGER NOT NULL DEFAULT 0,
 message TEXT NOT NULL DEFAULT '', snapshot TEXT NOT NULL DEFAULT '{}',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sync_task_logs (
 id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES sync_tasks(id),
 message TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS platform_downloads (
 id INTEGER PRIMARY KEY, platform TEXT NOT NULL REFERENCES platform_connections(platform),
 relative_path TEXT NOT NULL UNIQUE, original_name TEXT NOT NULL, checksum TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS platform_runtime (
 id INTEGER PRIMARY KEY CHECK(id=1), pid INTEGER NOT NULL, port INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sync_task_options (
 task_id INTEGER PRIMARY KEY REFERENCES sync_tasks(id), payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS platform_task_downloads (
 task_id INTEGER NOT NULL REFERENCES sync_tasks(id), download_id INTEGER NOT NULL REFERENCES platform_downloads(id),
 PRIMARY KEY(task_id,download_id)
);
CREATE TABLE IF NOT EXISTS raw_material_roots (
 id INTEGER PRIMARY KEY, term TEXT NOT NULL UNIQUE, directory TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS raw_material_files (
 id INTEGER PRIMARY KEY, project_id INTEGER REFERENCES projects(id), root_id INTEGER REFERENCES raw_material_roots(id),
 kind TEXT NOT NULL, relative_path TEXT NOT NULL, original_name TEXT NOT NULL, checksum TEXT NOT NULL,
 CHECK ((project_id IS NOT NULL) != (root_id IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS raw_download_context (
 download_id INTEGER PRIMARY KEY REFERENCES platform_downloads(id), kind TEXT NOT NULL DEFAULT '',
 term TEXT NOT NULL DEFAULT '', section_id INTEGER REFERENCES sections(id), status TEXT NOT NULL, note TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS raw_download_files (
 download_id INTEGER NOT NULL REFERENCES platform_downloads(id), raw_id INTEGER NOT NULL REFERENCES raw_material_files(id),
 PRIMARY KEY(download_id,raw_id)
);
CREATE TABLE IF NOT EXISTS course_cover_samples (
 offering_id INTEGER PRIMARY KEY REFERENCES offerings,
 directory TEXT NOT NULL, original_path TEXT NOT NULL, docx_path TEXT NOT NULL,
 source_section INTEGER NOT NULL REFERENCES sections, source_name TEXT NOT NULL,
 version TEXT NOT NULL, checksum TEXT NOT NULL, geometry_json TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS course_exam_samples (
 offering_id INTEGER PRIMARY KEY REFERENCES offerings,
 directory TEXT NOT NULL, original_path TEXT NOT NULL, docx_path TEXT NOT NULL,
 source_section INTEGER NOT NULL REFERENCES sections, source_name TEXT NOT NULL,
 version TEXT NOT NULL, checksum TEXT NOT NULL, geometry_json TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS group_film_reviews (
 task_id INTEGER NOT NULL REFERENCES tasks(id), group_id INTEGER NOT NULL REFERENCES work_groups(id),
 draft TEXT, official TEXT, revision INTEGER NOT NULL, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(task_id,group_id)
);
CREATE TABLE IF NOT EXISTS group_film_history (
 id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL, group_id INTEGER NOT NULL, snapshot TEXT NOT NULL,
 reviewed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(task_id,group_id) REFERENCES group_film_reviews(task_id,group_id)
);
CREATE TABLE IF NOT EXISTS individual_report_reviews (
 task_id INTEGER NOT NULL REFERENCES tasks(id), enrollment_id INTEGER NOT NULL REFERENCES enrollments(id),
 snapshot TEXT NOT NULL, revision INTEGER NOT NULL, saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(task_id,enrollment_id)
);

CREATE TABLE IF NOT EXISTS roster_removed (
 enrollment_id INTEGER PRIMARY KEY REFERENCES enrollments ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS archive_templates (
 id INTEGER PRIMARY KEY, number TEXT NOT NULL, name TEXT NOT NULL, version TEXT NOT NULL,
 assessment TEXT NOT NULL, required_fields TEXT NOT NULL, source TEXT NOT NULL,
 file_name TEXT NOT NULL, checksum TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(number,name,version)
);
CREATE TABLE IF NOT EXISTS archive_template_dates (
 template_id INTEGER PRIMARY KEY REFERENCES archive_templates ON DELETE CASCADE, displayed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS archive_template_history (
 path TEXT PRIMARY KEY, file_name TEXT NOT NULL, metadata TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS archive_mapping_migrated (
 id INTEGER PRIMARY KEY CHECK(id=1)
);
CREATE TABLE IF NOT EXISTS archive_rules (
 section_id INTEGER NOT NULL REFERENCES sections, number TEXT NOT NULL, settings TEXT NOT NULL,
 PRIMARY KEY(section_id,number)
);
CREATE TABLE IF NOT EXISTS archive_files (
 id INTEGER PRIMARY KEY, section_id INTEGER NOT NULL REFERENCES sections, number TEXT NOT NULL,
 path TEXT NOT NULL, origin TEXT NOT NULL, checksum TEXT NOT NULL, approved INTEGER NOT NULL DEFAULT 0,
 signed INTEGER NOT NULL DEFAULT 0, printing INTEGER NOT NULL DEFAULT 1,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(section_id,number,path)
);
CREATE TABLE IF NOT EXISTS archive_pending_mapping (
 file_id INTEGER PRIMARY KEY REFERENCES archive_files ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS archive_versions (
 id INTEGER PRIMARY KEY, section_id INTEGER NOT NULL REFERENCES sections, version INTEGER NOT NULL,
 directory TEXT NOT NULL UNIQUE, draft INTEGER NOT NULL, manifest TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(section_id,version)
);
CREATE TABLE IF NOT EXISTS archive_grade_checks (
 section_id INTEGER PRIMARY KEY REFERENCES sections, checksum TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS archive_exclusions (
 section_id INTEGER NOT NULL REFERENCES sections, number TEXT NOT NULL, path TEXT NOT NULL,
 PRIMARY KEY(section_id,number,path)
);

CREATE TABLE IF NOT EXISTS archive_assessment_rules (
 assessment TEXT NOT NULL, number TEXT NOT NULL, settings TEXT NOT NULL,
 PRIMARY KEY(assessment,number)
);

CREATE TABLE IF NOT EXISTS roster_checks (
 section_id INTEGER PRIMARY KEY REFERENCES sections,
 signature TEXT NOT NULL, checked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
