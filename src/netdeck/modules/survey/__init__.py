"""Offline customer interviews and site assessments."""

from netdeck.db import Migration, MigrationSet
from netdeck.registry import Module

from .agent import register
from .personal import initialize_catalog
from .photos import PhotoService
from .routes import router

SCHEMA = """
CREATE TABLE survey_libraries (
    digest TEXT PRIMARY KEY,
    content TEXT NOT NULL
);
CREATE TABLE survey_projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    library TEXT NOT NULL REFERENCES survey_libraries(digest),
    revision INTEGER NOT NULL DEFAULT 1,
    updated TEXT NOT NULL,
    fields TEXT NOT NULL
);
CREATE TABLE survey_sites (
    project INTEGER NOT NULL REFERENCES survey_projects(id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    name TEXT NOT NULL,
    PRIMARY KEY (project, id)
);
CREATE TABLE survey_objects (
    project INTEGER NOT NULL,
    site TEXT NOT NULL,
    id TEXT NOT NULL,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    PRIMARY KEY (project, id),
    FOREIGN KEY (project, site) REFERENCES survey_sites(project, id) ON DELETE CASCADE
);
CREATE TABLE survey_answers (
    project INTEGER NOT NULL REFERENCES survey_projects(id) ON DELETE CASCADE,
    context TEXT NOT NULL,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    PRIMARY KEY (project, context, question)
);
"""

ADVISOR = """
ALTER TABLE survey_projects ADD COLUMN blocked TEXT NOT NULL DEFAULT '[]';
ALTER TABLE survey_objects ADD COLUMN rack TEXT;
ALTER TABLE survey_objects ADD COLUMN fibers TEXT NOT NULL DEFAULT '[]';
CREATE TABLE survey_reviews (
    project INTEGER NOT NULL REFERENCES survey_projects(id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    status TEXT NOT NULL,
    reason TEXT NOT NULL,
    PRIMARY KEY (project, id)
);
CREATE TABLE survey_tasks (
    project INTEGER NOT NULL REFERENCES survey_projects(id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    context TEXT NOT NULL,
    question TEXT NOT NULL,
    details TEXT NOT NULL,
    PRIMARY KEY (project, id)
);
"""

PHYSICAL = """
ALTER TABLE survey_objects ADD COLUMN parent TEXT;
ALTER TABLE survey_objects ADD COLUMN quantity INTEGER NOT NULL DEFAULT 1;
ALTER TABLE survey_objects ADD COLUMN details TEXT NOT NULL DEFAULT '{}';
CREATE TABLE survey_photos (
    project INTEGER NOT NULL REFERENCES survey_projects(id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    digest TEXT NOT NULL,
    target TEXT NOT NULL,
    caption TEXT NOT NULL,
    rotation INTEGER NOT NULL,
    approved INTEGER NOT NULL,
    position INTEGER NOT NULL,
    PRIMARY KEY (project,id)
);
CREATE INDEX survey_photo_digest ON survey_photos(digest);
"""

EDITOR = """
CREATE TABLE survey_personal (
    id INTEGER PRIMARY KEY CHECK (id=1),
    revision INTEGER NOT NULL,
    definitions TEXT NOT NULL,
    seen TEXT NOT NULL DEFAULT '{}'
);
INSERT INTO survey_personal (id,revision,definitions) VALUES (1,0,'{"format_version":"1.2"}');
"""

VERSIONS = """
CREATE TABLE survey_versions (
    project INTEGER NOT NULL REFERENCES survey_projects(id) ON DELETE CASCADE,
    number INTEGER NOT NULL,
    completed TEXT NOT NULL,
    library TEXT NOT NULL REFERENCES survey_libraries(digest),
    snapshot TEXT NOT NULL,
    PRIMARY KEY (project, number)
);
CREATE TABLE survey_version_photos (
    project INTEGER NOT NULL,
    number INTEGER NOT NULL,
    id TEXT NOT NULL,
    digest TEXT NOT NULL,
    PRIMARY KEY (project, number, id),
    FOREIGN KEY (project, number) REFERENCES survey_versions(project, number) ON DELETE CASCADE
);
"""

MODULE = Module(
    id="survey",
    name="Bestandesaufnahme",
    description="Anforderungen, Infrastruktur und Planungsgrundlagen",
    icon="clipboard",
    kind="native",
    router=router,
    tools=register,
    service=PhotoService,
    migrations=MigrationSet(
        "survey",
        (
            Migration(1, SCHEMA),
            Migration(2, ADVISOR),
            Migration(3, PHYSICAL),
            Migration(4, EDITOR, initialize_catalog),
            Migration(5, VERSIONS),
        ),
    ),
)
