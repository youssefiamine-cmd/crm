# Part of the Commercial Jaltest project.
"""Reprise des intérêts sur des prospects DÉJÀ importés.

Pourquoi un script séparé et non un ré-import : l'assistant ne fait que créer.
Rejouer le même fichier classe les 493 lignes en doublons sur l'email ou le
téléphone et n'écrit rien ; supprimer le lot pour le réimporter détruirait 493
enregistrements et tout ce qui a été saisi dessus depuis.

Ce script ne crée aucun partenaire, n'en supprime aucun, et n'écrit qu'un seul
champ : jaltest_interest_ids. Par défaut il ne touche que les fiches qui n'ont
encore aucun intérêt — une gamme posée à la main ne sera pas écrasée (voir
--overwrite).

Il importe ses règles de lecture au module lui-même (split_interests,
LICENSE_ALIASES, HEADER_ALIASES…) : le backfill et l'assistant ne peuvent donc
pas diverger.

Mode par défaut : SIMULATION. Rien n'est écrit tant que --apply n'est pas
passé, et le compte rendu est le même dans les deux cas.

Exemple (PC maison, build 20260711) :

  & 'C:\\Program Files\\Odoo 19.0.20260711\\python\\python.exe' `
    'C:\\OdooProjects\\commercial_addons\\commercial_jaltest\\tools\\backfill_interests.py' `
    --conf 'C:\\Program Files\\Odoo 19.0.20260711\\server\\odoo.conf' `
    --addons-path 'C:\\Program Files\\Odoo 19.0.20260711\\server\\odoo\\addons,C:\\OdooProjects\\commercial_addons' `
    -d commercial_jaltest_db `
    --file 'C:\\chemin\\vers\\Prospects Jaltest.xlsx'

puis la même commande avec --apply une fois le compte rendu relu.
"""

import argparse
import collections
import os
import sys

from openpyxl import load_workbook


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--conf', required=True, help="odoo.conf du build")
    parser.add_argument('--addons-path', required=True)
    parser.add_argument('-d', '--database', required=True)
    parser.add_argument('--file', required=True, help="le .xlsx d'origine")
    parser.add_argument(
        '--apply', action='store_true',
        help="écrit réellement ; sans lui, simulation sans aucune écriture")
    parser.add_argument(
        '--overwrite', action='store_true',
        help="écrase aussi les fiches qui portent déjà des intérêts "
             "(par défaut elles sont laissées intactes)")
    parser.add_argument(
        '--batch-label', default='',
        help="ne traiter que les fiches dont import_batch contient ce texte")
    parser.add_argument(
        '--include-outside-pipeline', action='store_true',
        help="écrire aussi sur des fiches sans commercial_stage — "
             "fournisseurs, salariés, société : à n'utiliser qu'en "
             "connaissance de cause")
    return parser.parse_args(argv)


def main(argv):
    args = parse_args(argv)

    # Le python fourni avec Odoo n'a pas le serveur sur son sys.path quand on
    # lui donne un script quelconque : odoo.conf vit à la racine de ce
    # serveur, on s'en sert pour la retrouver sans la redemander.
    server_dir = os.path.dirname(os.path.abspath(args.conf))
    if server_dir not in sys.path:
        sys.path.insert(0, server_dir)

    from odoo.tools import config
    config.parse_config([
        '-c', args.conf,
        '-d', args.database,
        '--addons-path', args.addons_path,
    ])

    from odoo.modules.registry import Registry
    from odoo.api import Environment, SUPERUSER_ID
    from odoo.addons.commercial_jaltest.wizard.prospect_import import (
        LICENSE_ALIASES, normalize, normalize_phone, split_interests,
        strip_license_prefix,
    )

    workbook = load_workbook(args.file, data_only=True)
    sheet = workbook.active
    rows = [list(row) for row in sheet.iter_rows(values_only=True)]
    if not rows:
        print("Fichier vide.")
        return 1

    registry = Registry(args.database)
    with registry.cursor() as cr:
        env = Environment(cr, SUPERUSER_ID, {})
        Wizard = env['commercial.prospect.import']

        # Même repérage de colonnes que l'assistant, donc mêmes alias.
        header_index = next(
            (i for i, row in enumerate(rows)
             if any(cell not in (None, '') for cell in row)), None)
        mapping, _ignored = Wizard._map_headers(rows[header_index])
        columns = {field: index for index, field in mapping.items()}
        for needed in ('jaltest_interest_ids',):
            if needed not in columns:
                print("Aucune colonne « Intérêts » dans ce fichier : "
                      "rien à reprendre.")
                return 1

        # Index email/téléphone -> partenaire, construits une seule fois.
        #
        # L'index couvre TOUS les partenaires, pas seulement ceux issus d'un
        # import : restreindre à import_batch faisait passer pour « absente »
        # toute fiche saisie à la main. En contrepartie une ligne peut tomber
        # sur un fournisseur ou un salarié, d'où le classement ci-dessous et
        # le refus d'écrire hors pipeline sans --include-outside-pipeline.
        domain = []
        if args.batch_label:
            domain = [('import_batch', 'ilike', args.batch_label)]
        partners = env['res.partner'].search(domain)
        by_email, by_phone = {}, {}
        for partner in partners:
            if partner.email:
                by_email.setdefault(partner.email.strip().lower(), partner)
            key = normalize_phone(partner.phone)
            if key:
                by_phone.setdefault(key, partner)

        catalogue = {
            interest.code: interest.id
            for interest in env['jaltest.interest']
                               .with_context(active_test=False).search([])
        }

        stats = dict(rows=0, matched_email=0, matched_phone=0, unmatched=0,
                     no_interest_cell=0, already_filled=0, unchanged=0,
                     to_update=0, links=0,
                     from_import=0, manual_pipeline=0, outside_pipeline=0)
        outside_samples = []
        wanted = {}          # partner -> [codes]
        missing_codes = {}   # code -> libellé lisible
        unmatched_samples = []
        # Diagnostics : combien de gammes par ligne, et combien de lignes
        # multi-gammes n'ont pas de fiche en face. Sans ça, un total de liens
        # trop bas ressemble à un bug de lecture alors que ce sont les lignes
        # qui manquent.
        sizes = collections.Counter()
        multi_total = multi_unmatched = 0

        for raw in rows[header_index + 1:]:
            if all(cell in (None, '') or str(cell).strip() == ''
                   for cell in raw):
                continue
            stats['rows'] += 1

            def cell(field):
                index = columns.get(field)
                if index is None or index >= len(raw):
                    return None
                return raw[index]

            raw_cell = cell('jaltest_interest_ids')
            is_multi = len(split_interests(raw_cell)) > 1
            if is_multi:
                multi_total += 1

            email = str(cell('email') or '').strip().lower()
            phone = normalize_phone(cell('phone'))
            partner = (by_email.get(email) if email else None) \
                or (by_phone.get(phone) if phone else None)
            if not partner:
                stats['unmatched'] += 1
                if is_multi:
                    multi_unmatched += 1
                if len(unmatched_samples) < 10:
                    unmatched_samples.append(
                        str(cell('name') or '').strip() or email or phone)
                continue
            stats['matched_email' if email in by_email else 'matched_phone'] += 1

            # D'où vient la fiche retrouvée ? Une ligne du fichier qui tombe
            # sur un fournisseur n'est pas une reprise, c'est une pollution.
            if partner.import_batch:
                stats['from_import'] += 1
            elif partner.commercial_stage:
                stats['manual_pipeline'] += 1
            else:
                stats['outside_pipeline'] += 1
                if len(outside_samples) < 10:
                    outside_samples.append(partner.display_name)
                if not args.include_outside_pipeline:
                    continue

            codes = []
            for fragment, token in split_interests(raw_cell):
                code = LICENSE_ALIASES.get(token)
                if not code:
                    # Hors table d'alias ne veut pas dire hors catalogue : une
                    # gamme creee lors d'un import precedent existe bien, et
                    # l'annoncer « a creer » ferait lire un faux compte rendu.
                    code = strip_license_prefix(normalize(fragment))
                    if code and code not in catalogue:
                        missing_codes.setdefault(code, fragment.strip().upper())
                if code and code not in codes:
                    codes.append(code)
            sizes[len(codes)] += 1
            if not codes:
                stats['no_interest_cell'] += 1
                continue

            if partner.jaltest_interest_ids and not args.overwrite:
                stats['already_filled'] += 1
                continue
            wanted[partner] = codes

        # Gammes absentes du catalogue : annoncées, puis créées seulement
        # en mode --apply.
        if missing_codes:
            print("\nGammes absentes du catalogue :")
            for code, label in sorted(missing_codes.items()):
                print("  %-28s (%s)" % (label, code))
            if args.apply:
                created = env['jaltest.interest'].create([
                    {'name': label, 'code': code, 'sequence': 90}
                    for code, label in sorted(missing_codes.items())
                    if code not in catalogue
                ])
                catalogue.update({i.code: i.id for i in created})

        # Une écriture par jeu d'intérêts identique, pas une par fiche.
        groups = {}
        for partner, codes in wanted.items():
            ids = tuple(catalogue[c] for c in codes if c in catalogue)
            if not ids:
                continue
            if set(ids) == set(partner.jaltest_interest_ids.ids):
                stats['unchanged'] += 1
                continue
            groups.setdefault(ids, env['res.partner'])
            groups[ids] |= partner

        for ids, group in groups.items():
            stats['to_update'] += len(group)
            stats['links'] += len(group) * len(ids)
            if args.apply:
                group.write({'jaltest_interest_ids': [(6, 0, list(ids))]})

        print("\n=== %s ===" % ("ÉCRITURE" if args.apply else "SIMULATION"))
        print("  lignes lues                        : %s" % stats['rows'])
        print("  appariées sur email                : %s" % stats['matched_email'])
        print("  appariées sur téléphone            : %s" % stats['matched_phone'])
        print("    dont issues d'un import          : %s" % stats['from_import'])
        print("    dont saisies à la main (pipeline): %s" % stats['manual_pipeline'])
        print("    dont HORS pipeline (ignorées)    : %s" % stats['outside_pipeline'])
        print("  non retrouvées en base             : %s" % stats['unmatched'])
        print("  cellule Intérêts vide              : %s" % stats['no_interest_cell'])
        print("  déjà renseignées, laissées telles  : %s" % stats['already_filled'])
        print("  déjà identiques                    : %s" % stats['unchanged'])
        print("  fiches à mettre à jour             : %s" % stats['to_update'])
        print("  liens à créer                      : %s" % stats['links'])
        print("  écritures groupées                 : %s" % len(groups))
        print("  gammes par ligne appariée          : %s"
              % ", ".join("%s→%s ligne(s)" % (size, count)
                          for size, count in sorted(sizes.items())))
        print("  lignes multi-gammes dans le fichier: %s" % multi_total)
        print("  … dont sans fiche en base          : %s" % multi_unmatched)
        if unmatched_samples:
            print("  exemples non retrouvés             : %s"
                  % ", ".join(unmatched_samples))
        if outside_samples:
            print("  exemples hors pipeline             : %s"
                  % ", ".join(outside_samples))

        by_id = {v: k for k, v in catalogue.items()}
        print("\n--- jeux d'intérêts à écrire ---")
        for ids, group in sorted(groups.items(),
                                 key=lambda kv: -len(kv[1])):
            print("  %-40s %s fiche(s)"
                  % ("+".join(by_id.get(i, str(i)) for i in ids), len(group)))
        print("--- gammes hors catalogue rencontrées : %s ---"
              % (len(missing_codes) or "aucune"))
        for code, label in sorted(missing_codes.items()):
            print("  %-40s (%s)" % (label, code))

        if args.apply:
            cr.commit()
            print("\nÉcrit et validé.")
        else:
            cr.rollback()
            print("\nRien n'a été écrit. Relancer avec --apply pour appliquer.")
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
