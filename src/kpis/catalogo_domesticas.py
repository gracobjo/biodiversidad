"""Especies domésticas que no entran en un índice de fauna silvestre.

El perro no está en esta lista. Sale por el epíteto ``familiaris``, el mismo
criterio que ya separa el lobo del perro, porque su ficha de especie sigue
siendo *Canis lupus*. *Sus scrofa* (jabalí) no es doméstico: el nombre tiene
que coincidir con el binomial, no con el género.
"""

from __future__ import annotations

from sqlalchemy import func, or_, select

from models import Ocurrencia, Taxon

# Nombre científico y por qué se deja fuera.
DOMESTICAS: tuple[tuple[str, str], ...] = (
    ("Homo sapiens", "Persona; no es fauna silvestre."),
    ("Felis catus", "Gato doméstico."),
    ("Bos taurus", "Vaca o toro doméstico."),
    ("Ovis aries", "Oveja doméstica."),
    ("Capra hircus", "Cabra doméstica."),
    ("Equus caballus", "Caballo doméstico."),
    ("Equus asinus", "Burro o asno doméstico."),
    ("Sus domesticus", "Cerdo doméstico. El jabalí, Sus scrofa, no entra aquí."),
)


def clausula_nombre_domestico():
    """Registros cuya especie, por clave o por nombre, está en la lista.

    Compara ``species_key`` (y ``taxon_key``) con la ficha, y también el
    nombre del propio registro. Así entra una subespecie o un sinónimo
    cuya ficha de especie ya es doméstica, y un nombre canónico escrito
    con la cita del autor.
    """
    nombres = tuple(nombre.lower() for nombre, _motivo in DOMESTICAS)
    partes_taxon = []
    partes_registro = []
    for nombre in nombres:
        canonico = func.lower(func.coalesce(Taxon.canonical_name, ""))
        cientifico = func.lower(func.coalesce(Taxon.scientific_name, ""))
        partes_taxon.extend(
            (
                canonico == nombre,
                cientifico == nombre,
                canonico.like(nombre + " %"),
                cientifico.like(nombre + " %"),
            )
        )
        for columna in (Ocurrencia.scientific_name, Ocurrencia.accepted_scientific_name):
            texto = func.lower(func.coalesce(columna, ""))
            partes_registro.append(texto == nombre)
            partes_registro.append(texto.like(nombre + " %"))
    claves = select(Taxon.taxon_key).where(or_(*partes_taxon))
    especie = func.coalesce(Ocurrencia.species_key, Ocurrencia.taxon_key)
    return or_(especie.in_(claves), Ocurrencia.taxon_key.in_(claves), *partes_registro)
