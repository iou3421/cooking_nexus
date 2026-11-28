-- Cooking Nexus schema (MySQL 8). Generated from app/models.py.
-- The app also creates these tables automatically on startup.

CREATE DATABASE IF NOT EXISTS cooking_nexus CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE cooking_nexus;

CREATE TABLE users (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	email VARCHAR(255) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	display_name VARCHAR(80) NOT NULL, 
	dietary_preferences JSON NOT NULL, 
	token_version INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);

CREATE UNIQUE INDEX ix_users_email ON users (email);

CREATE TABLE pantry_items (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	quantity FLOAT NOT NULL, 
	unit VARCHAR(20) NOT NULL, 
	expiration_date DATE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_pantry_items_user_id ON pantry_items (user_id);

CREATE TABLE recipes (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	source_type VARCHAR(20) NOT NULL, 
	source_label VARCHAR(200), 
	author_user_id INTEGER, 
	title VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	image_url VARCHAR(500), 
	prep_time_minutes INTEGER, 
	cost_band VARCHAR(10), 
	dietary_tags JSON NOT NULL, 
	ingredients JSON NOT NULL, 
	instructions JSON NOT NULL, 
	is_published BOOL NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(author_user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_recipes_source_type ON recipes (source_type);
CREATE INDEX ix_recipes_author_user_id ON recipes (author_user_id);

CREATE TABLE shopping_list_items (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	quantity FLOAT NOT NULL, 
	unit VARCHAR(20) NOT NULL, 
	is_checked BOOL NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_shopping_list_items_user_id ON shopping_list_items (user_id);

CREATE TABLE comments (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	recipe_id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	body VARCHAR(1000) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(recipe_id) REFERENCES recipes (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_comments_recipe_id ON comments (recipe_id);

CREATE TABLE favorites (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	recipe_id INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, recipe_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(recipe_id) REFERENCES recipes (id) ON DELETE CASCADE
);

CREATE INDEX ix_favorites_user_id ON favorites (user_id);

CREATE TABLE recipe_likes (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	recipe_id INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, recipe_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(recipe_id) REFERENCES recipes (id) ON DELETE CASCADE
);

CREATE INDEX ix_recipe_likes_recipe_id ON recipe_likes (recipe_id);
