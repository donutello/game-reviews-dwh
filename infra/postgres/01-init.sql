-- Выполняется один раз, при создании тома базы данных.
create database superset;
\connect warehouse
create extension if not exists vector;
create extension if not exists pg_trgm;
create schema if not exists staging;
create schema if not exists ml;
create schema if not exists meta;
create schema if not exists stream;
