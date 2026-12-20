-- Benchmark Schema C: Klinik / Hastane (clinic_eval)
CREATE SCHEMA IF NOT EXISTS clinic_eval;

CREATE TABLE IF NOT EXISTS clinic_eval.clinics (
    clinic_id INT PRIMARY KEY,
    clinic_name TEXT NOT NULL,
    floor_no INT NOT NULL
);

CREATE TABLE IF NOT EXISTS clinic_eval.patients (
    patient_id INT PRIMARY KEY,
    patient_name TEXT NOT NULL,
    birth_year INT NOT NULL,
    city TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clinic_eval.visits (
    visit_id INT PRIMARY KEY,
    patient_id INT NOT NULL REFERENCES clinic_eval.patients(patient_id),
    clinic_id INT NOT NULL REFERENCES clinic_eval.clinics(clinic_id),
    visit_date DATE NOT NULL,
    visit_fee NUMERIC(10, 2) NOT NULL,
    visit_status TEXT NOT NULL
);
