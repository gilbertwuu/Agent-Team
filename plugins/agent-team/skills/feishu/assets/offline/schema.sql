CREATE TABLE daylog (kind TEXT PRIMARY KEY, at_time TEXT NOT NULL, n INTEGER DEFAULT 1);
--> statement-breakpoint
CREATE TABLE daytest (id INTEGER PRIMARY KEY, slot TEXT NOT NULL UNIQUE, val TEXT NOT NULL, at_time TEXT NOT NULL);

--> statement-breakpoint
CREATE TABLE sessions (opened INTEGER PRIMARY KEY, closed INTEGER);
