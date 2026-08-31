#!/bin/bash
# run_tests_local.sh
# Script de secours pour exécuter les tests localement sans Docker, si Odoo est installé.
# Utilisation: ./run_tests_local.sh <nom_base_de_donnees>

DB_NAME=$1

if [ -z "$DB_NAME" ]; then
    echo "Veuillez fournir le nom de la base de données Odoo de test."
    echo "Exemple: ./run_tests_local.sh test_db"
    exit 1
fi

if ! command -v odoo-bin &> /dev/null; then
    echo "Erreur: odoo-bin introuvable dans le PATH local."
    echo "Ce script est destiné à être exécuté dans un environnement où Odoo est directement installé."
    exit 1
fi

echo "Exécution des tests unitaires pour le module commercial_jaltest..."
odoo-bin -i commercial_jaltest --test-enable --stop-after-init -d "$DB_NAME"
