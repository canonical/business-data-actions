create schema app;

create table app.orders (
    id varchar,
    amount numeric(10, 2),
    updated_at timestamp
);

insert into app.orders values
    ('o1', 10.00, '2026-01-01'),
    ('o2', 20.00, '2026-01-01');
