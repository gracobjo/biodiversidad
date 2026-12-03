CREATE DATABASE IF NOT EXISTS gbif_biodiversidad
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE gbif_biodiversidad;

-- 1. Taxones (Taxon API v2 search/info; categoría UICN global: Species API v1)
CREATE TABLE IF NOT EXISTS taxones (
    taxon_key INT PRIMARY KEY,
    scientific_name VARCHAR(255) NOT NULL,
    canonical_name VARCHAR(255),
    taxon_rank VARCHAR(50),
    taxonomic_status VARCHAR(50),
    kingdom VARCHAR(100),
    phylum VARCHAR(100),
    class_name VARCHAR(100),
    order_name VARCHAR(100),
    family VARCHAR(100),
    genus VARCHAR(100),
    species VARCHAR(150),
    iucn_categoria VARCHAR(8),
    nombre_comun_es VARCHAR(255),
    enriquecido_en DATETIME,
    raw_json JSON,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 1b. Nombres comunes (incluidos en Taxon API v2 /info)
CREATE TABLE IF NOT EXISTS nombres_vernaculos (
    id INT AUTO_INCREMENT PRIMARY KEY,
    taxon_key INT NOT NULL,
    nombre VARCHAR(255) NOT NULL,
    idioma VARCHAR(3) NOT NULL,
    fuente VARCHAR(255),
    CONSTRAINT fk_vernaculo_taxon FOREIGN KEY (taxon_key)
        REFERENCES taxones(taxon_key) ON DELETE CASCADE ON UPDATE CASCADE,
    INDEX idx_vernaculo_taxon (taxon_key)
) ENGINE=InnoDB;

-- 2. Tabla de Organizaciones (Endpoint: /v1/organization/{key})
CREATE TABLE IF NOT EXISTS organizaciones (
    organization_key CHAR(36) PRIMARY KEY,
    title VARCHAR(500) NOT NULL,
    country CHAR(2),
    city VARCHAR(150),
    latitude DECIMAL(10, 7),
    longitude DECIMAL(10, 7),
    homepage VARCHAR(500),
    raw_json JSON,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 3. Tabla de Datasets (Endpoint: /v1/dataset/{key})
CREATE TABLE IF NOT EXISTS datasets (
    dataset_key CHAR(36) PRIMARY KEY,
    organization_key CHAR(36),
    title VARCHAR(500) NOT NULL,
    dataset_type VARCHAR(50),
    license VARCHAR(255),
    doi VARCHAR(150),
    raw_json JSON,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_dataset_org FOREIGN KEY (organization_key)
        REFERENCES organizaciones(organization_key)
        ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB;

-- 4. Tabla de Ocurrencias (Endpoint: /v1/occurrence/search)
CREATE TABLE IF NOT EXISTS ocurrencias (
    occurrence_key BIGINT PRIMARY KEY,
    taxon_key INT,
    species_key INT,
    dataset_key CHAR(36),
    organization_key CHAR(36),
    
    -- Taxonomía a nivel de registro (distingue lupus vs familiaris)
    scientific_name VARCHAR(255),
    accepted_scientific_name VARCHAR(255),
    taxon_rank VARCHAR(50),
    specific_epithet VARCHAR(100),
    infraspecific_epithet VARCHAR(100),
    
    -- Espacio y tiempo
    country_code CHAR(2),
    state_province VARCHAR(150),
    comunidad_gadm VARCHAR(150),
    provincia_gadm VARCHAR(150),
    municipio_gadm VARCHAR(150),
    locality TEXT,
    decimal_latitude DECIMAL(10, 7),
    decimal_longitude DECIMAL(10, 7),
    coordinate_uncertainty_m DECIMAL(10, 2),
    event_date VARCHAR(50),
    year INT,
    month INT,
    day INT,
    
    -- Evidencia, estado y trazabilidad
    basis_of_record VARCHAR(80),
    occurrence_status VARCHAR(50),
    vitality VARCHAR(50),
    individual_count INT,
    sex VARCHAR(50),
    life_stage VARCHAR(50),
    recorded_by TEXT,
    identified_by TEXT,
    catalog_number VARCHAR(150),
    institution_code VARCHAR(100),
    license VARCHAR(255),
    licencia VARCHAR(20),
    gbif_url VARCHAR(255),
    issues TEXT,
    retirado_en DATETIME NULL,
    
    -- Registro íntegro en JSON
    raw_json JSON,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    
    CONSTRAINT fk_occ_taxon FOREIGN KEY (taxon_key)
        REFERENCES taxones(taxon_key) ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT fk_occ_species FOREIGN KEY (species_key)
        REFERENCES taxones(taxon_key) ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT fk_occ_dataset FOREIGN KEY (dataset_key)
        REFERENCES datasets(dataset_key) ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT fk_occ_org FOREIGN KEY (organization_key)
        REFERENCES organizaciones(organization_key) ON DELETE SET NULL ON UPDATE CASCADE,
        
    -- Índices para acelerar las consultas exploratorias en el notebook
    INDEX idx_occ_country_year (country_code, year),
    INDEX idx_occ_taxon_rank (taxon_rank, specific_epithet),
    INDEX idx_occ_comunidad (comunidad_gadm),
    INDEX idx_occ_basis (basis_of_record),
    INDEX idx_occ_coords (decimal_latitude, decimal_longitude),
    INDEX idx_occ_species (species_key),
    INDEX idx_occ_licencia (licencia)
) ENGINE=InnoDB;

-- Registro mínimo de cada descarga. La Fase 8 añadirá columnas.
CREATE TABLE IF NOT EXISTS ingestas (
    id INT AUTO_INCREMENT PRIMARY KEY,
    taxon_key INT NOT NULL,
    filtros JSON NOT NULL,
    total_gbif INT NOT NULL,
    descargados INT NOT NULL,
    inicio DATETIME NOT NULL,
    fin DATETIME NULL,
    estado VARCHAR(20) NOT NULL,
    nuevos INT NULL,
    actualizados INT NULL,
    mensaje_error TEXT NULL,
    metodo VARCHAR(20) NULL,
    doi VARCHAR(120) NULL,
    trozos JSON NULL,
    INDEX idx_ingesta_taxon (taxon_key)
) ENGINE=InnoDB;

-- Totales del grupo de referencia (clase) por país, año y mes, para normalizar tendencias.
CREATE TABLE IF NOT EXISTS esfuerzo_referencia (
    clase VARCHAR(100) NOT NULL,
    pais CHAR(2) NOT NULL,
    gadm_gid VARCHAR(32) NOT NULL DEFAULT '',
    ambito VARCHAR(20) NOT NULL DEFAULT 'completo',
    anio INT NOT NULL,
    mes INT NOT NULL,
    total INT NOT NULL,
    consultado_en DATETIME NOT NULL,
    PRIMARY KEY (clase, pais, gadm_gid, ambito, anio, mes),
    INDEX idx_esfuerzo_clase_pais (clase, pais)
) ENGINE=InnoDB;

-- Scripts de migraciones/ ya anotados. herramientas/migrar.py la crea si falta.
CREATE TABLE IF NOT EXISTS migraciones_aplicadas (
    nombre VARCHAR(255) PRIMARY KEY,
    aplicada_en DATETIME NOT NULL
) ENGINE=InnoDB;