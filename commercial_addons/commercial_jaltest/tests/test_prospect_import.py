# Part of the Commercial Jaltest project.
"""L'import doit accepter les fichiers que l'utilisateur fabrique réellement.

Trois exigences distinctes, une classe pour chacune :

- « Nom complet » doit se remplir quand la colonne est là et ne rien casser
  quand elle ne l'est pas — le champ est facultatif par construction, beaucoup
  de fichiers n'ont pas de personne à contacter.
- Les en-têtes affichés par la liste Prospects doivent s'importer tels quels :
  c'est l'écran que l'utilisateur recopie.
- Le modèle téléchargeable doit être lisible par l'import lui-même. Un modèle
  qui contredit HEADER_ALIASES est le pire des cas : le fichier vient de nous.
"""

import base64
import io

from odoo import fields
from odoo.addons.commercial_jaltest.wizard.prospect_import import (
    HEADER_ALIASES,
    TEMPLATE_HEADERS,
    normalize,
)
from odoo.tests import TransactionCase, tagged

try:
    from openpyxl import Workbook
except ImportError:  # pragma: no cover
    Workbook = None


class ProspectImportCase(TransactionCase):
    """Fabrique un .xlsx en mémoire et le fait passer par l'assistant.

    Aucun test ici : seulement l'outillage partagé par les classes ci-dessous.
    """

    def _xlsx(self, headers, rows):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(headers)
        for row in rows:
            sheet.append(row)
        stream = io.BytesIO()
        workbook.save(stream)
        return base64.b64encode(stream.getvalue())

    def _run_import(self, headers, rows):
        wizard = self.env['commercial.prospect.import'].create({
            'file_data': self._xlsx(headers, rows),
            'file_name': "prospects.xlsx",
        })
        wizard.action_preview()
        wizard.action_import()
        return wizard, self.env['res.partner'].search([
            ('import_batch', '=', wizard.import_batch)])

    def _codes(self, partner):
        """Les codes des gammes d'un partenaire, dans l'ordre d'affichage."""
        return partner.jaltest_interest_ids.mapped('code')

    def setUp(self):
        super().setUp()
        if Workbook is None:
            self.skipTest("openpyxl absent : l'import ne peut pas être joué.")


@tagged('post_install', '-at_install')
class TestProspectImportContactName(ProspectImportCase):

    def test_column_present_one_row_filled_one_empty(self):
        """Le cas courant : la colonne existe, toutes les lignes ne l'ont pas."""
        wizard, partners = self._run_import(
            ["Nom", "Nom complet", "Email", "Statut"],
            [
                ["Garage Amrani", "Youssef Amrani", "amrani@example.com", "Intéressé"],
                ["Atelier Benjelloun", "", "benjelloun@example.com", "À qualifier"],
            ],
        )
        self.assertEqual(wizard.created_count, 2)

        amrani = partners.filtered(lambda p: p.name == "Garage Amrani")
        benjelloun = partners.filtered(lambda p: p.name == "Atelier Benjelloun")

        self.assertEqual(amrani.contact_full_name, "Youssef Amrani")
        self.assertFalse(
            benjelloun.contact_full_name,
            "Une cellule vide doit donner un champ vide, pas la chaîne ''.")

    def test_column_absent_entirely(self):
        """Les fichiers existants n'ont pas cette colonne : rien ne doit changer."""
        wizard, partners = self._run_import(
            ["Nom", "Email", "Statut"],
            [["Transports Sqalli", "sqalli@example.com", "Intéressé"]],
        )
        self.assertEqual(wizard.created_count, 1)
        self.assertFalse(partners.contact_full_name)
        self.assertEqual(partners.name, "Transports Sqalli")

    def test_header_alias_is_accepted(self):
        """« Interlocuteur » doit être reconnu comme « Nom complet ».

        La correspondance des en-têtes est insensible à la casse et aux
        accents ; ce test vérifie qu'une orthographe alternative n'atterrit pas
        dans les colonnes ignorées.
        """
        wizard, partners = self._run_import(
            ["Nom", "INTERLOCUTEUR", "Email"],
            [["Sté Chraibi", "Karim Chraibi", "chraibi@example.com"]],
        )
        self.assertEqual(partners.contact_full_name, "Karim Chraibi")
        self.assertNotIn(
            "INTERLOCUTEUR", wizard.ignored_columns or "",
            "L'alias doit être reconnu, pas listé comme colonne ignorée.")

    def test_company_name_is_untouched_by_the_new_column(self):
        """« Nom » reste la raison sociale, « Nom complet » la personne.

        Les deux colonnes sont voisines et leurs alias se ressemblent : ce test
        existe pour qu'une future entrée dans HEADER_ALIASES ne fasse pas
        glisser l'une dans l'autre.
        """
        _wizard, partners = self._run_import(
            ["Nom", "Nom complet", "Email"],
            [["Garage Tazi", "Nabil Tazi", "tazi@example.com"]],
        )
        self.assertEqual(partners.name, "Garage Tazi")
        self.assertEqual(partners.contact_full_name, "Nabil Tazi")


@tagged('post_install', '-at_install')
class TestProspectImportDisplayedLabels(ProspectImportCase):
    """Les en-têtes de la liste Prospects doivent s'importer tels quels.

    L'utilisateur fabrique son fichier à partir de l'écran. Si « Entreprise »
    n'est pas reconnu, l'import s'arrête sur « Aucune colonne Nom » ; si
    « Intérêts » ne l'est pas, la licence est perdue sans que rien ne le dise.
    Ces tests fixent les libellés affichés
    (views/res_partner_views.xml:187-198), pas des alias de confort.
    """

    def test_displayed_labels_import_cleanly(self):
        """Les huit libellés de la liste, et les valeurs qui atterrissent."""
        wizard, partner = self._run_import(
            ["Entreprise", "Nom complet", "Email", "Téléphone", "Date",
             "Pays", "Intérêts", "État", "Type / Réseau social"],
            [["Garage Idrissi", "Hicham Idrissi", "idrissi@labels.test",
              "0699887766", "12/03/2026", "Maroc", "CV", "Intéressé",
              "Facebook"]],
        )
        self.assertEqual(wizard.created_count, 1)
        self.assertFalse(
            wizard.ignored_columns,
            "Aucune colonne de la liste ne doit finir en colonne ignorée.")
        self.assertEqual(partner.name, "Garage Idrissi")
        self.assertEqual(partner.contact_full_name, "Hicham Idrissi")
        # Les deux valeurs qui se perdaient : « Intérêts » n'était pas reconnu,
        # donc la gamme n'était jamais écrite, et « Entreprise » non plus,
        # donc l'import n'allait même pas jusque-là.
        self.assertEqual(self._codes(partner), ['cv'])
        self.assertEqual(partner.prospect_status, 'interested')
        self.assertEqual(partner.country_id.code, 'MA')
        self.assertEqual(partner.social_source, 'facebook')
        self.assertEqual(
            fields.Date.to_string(partner.prospect_date), '2026-03-12')

    def test_singular_interet_is_accepted(self):
        """« Intérêt » au singulier : quelqu'un l'écrira."""
        _wizard, partner = self._run_import(
            ["Entreprise", "Email", "Intérêt"],
            [["Sté Alaoui", "alaoui@labels.test", "Marine"]],
        )
        self.assertEqual(self._codes(partner), ['marine'])

    def test_unknown_extra_column_is_ignored_not_rejected(self):
        """Un fichier de travail porte des colonnes qui ne nous concernent pas."""
        wizard, partner = self._run_import(
            ["Entreprise", "Email", "Intérêts", "État", "Commentaire interne"],
            [["Transports Bennani", "bennani@labels.test", "Trucks",
              "À qualifier", "rappeler après le salon"]],
        )
        self.assertEqual(wizard.created_count, 1)
        # « Trucks » est resté un alias, mais pointe désormais CV : un ancien
        # fichier s'importe toujours, sur la nouvelle gamme.
        self.assertEqual(self._codes(partner), ['cv'])
        self.assertEqual(partner.prospect_status, 'pending')
        self.assertIn(
            "Commentaire interne", wizard.ignored_columns or "",
            "Une colonne inconnue doit être signalée dans l'aperçu, pas "
            "silencieusement avalée ni bloquante.")

    def test_social_column_absent_leaves_the_field_empty(self):
        """La colonne a quitté la liste mais pas l'import ; l'omettre est licite.

        En-tête « Nom » et non « Entreprise », volontairement : ce test est un
        témoin, pas une vérification du nouvel alias. Il doit passer avant
        comme après l'ajout, sans quoi il ne prouve rien sur social_source.
        """
        _wizard, partner = self._run_import(
            ["Nom", "Email", "État"],
            [["Atelier Ouazzani", "ouazzani@labels.test", "Intéressé"]],
        )
        self.assertFalse(partner.social_source)
        self.assertEqual(partner.prospect_status, 'interested')


@tagged('post_install', '-at_install')
class TestJaltestPrefixedLicenceValues(ProspectImportCase):
    """Le fichier fournisseur préfixe tout : « JALTEST CV », « JALTEST MHE ».

    Les 498 lignes du premier import réel sont toutes arrivées avec Intérêts
    vide parce qu'aucune de ces valeurs ne correspondait à la liste d'alors.
    """

    def test_every_prefixed_value_resolves(self):
        rows = [["Sté %s" % key.upper(), "%s@prefix.test" % key,
                 "JALTEST %s" % key.upper()]
                for key in ('cv', 'agv', 'ohw', 'mhe', 'marine', 'university')]
        wizard, partners = self._run_import(
            ["Entreprise", "Email", "Intérêts"], rows)
        self.assertEqual(wizard.created_count, 6)
        self.assertEqual(
            {p.name: p.jaltest_interest_ids.code for p in partners},
            {"Sté CV": 'cv', "Sté AGV": 'agv', "Sté OHW": 'ohw',
             "Sté MHE": 'mhe', "Sté MARINE": 'marine',
             "Sté UNIVERSITY": 'university'})

    def test_unrecognised_value_creates_the_gamme(self):
        """« TOOLS SELF-DEVELOPMENTS » : 2 lignes du fichier réel.

        La gamme n'est pas au catalogue : elle est créée, parce que l'aperçu
        l'a annoncée avant écriture. La ligne n'est jamais rejetée.
        """
        wizard, partner = self._run_import(
            ["Entreprise", "Email", "Intérêts"],
            [["Outillage Saidi", "saidi@prefix.test",
              "TOOLS SELF-DEVELOPMENTS"]],
        )
        self.assertEqual(wizard.created_count, 1,
                         "Une valeur inconnue ne rejette pas la ligne.")
        self.assertEqual(self._codes(partner), ['tools self developments'])
        self.assertEqual(partner.jaltest_interest_ids.name,
                         "TOOLS SELF-DEVELOPMENTS")

    def test_multi_value_keeps_every_interest(self):
        """34 lignes du fichier réel portent deux gammes ou plus.

        Remplace test_multi_value_stays_empty_until_decided, qui épinglait le
        comportement d'avant — champ vide — précisément pour que son
        remplacement soit un acte délibéré. Il l'est : c'est la raison d'être
        du passage en Many2many.
        """
        wizard, partner = self._run_import(
            ["Entreprise", "Email", "Intérêts"],
            [["Transports Mixte", "mixte@prefix.test",
              "JALTEST CV, JALTEST OHW, JALTEST MHE"]],
        )
        self.assertEqual(wizard.created_count, 1)
        self.assertEqual(sorted(self._codes(partner)), ['cv', 'mhe', 'ohw'])

    def test_five_interests_in_one_cell(self):
        """La ligne la plus chargée du fichier réel."""
        _wizard, partner = self._run_import(
            ["Entreprise", "Email", "Intérêts"],
            [["Sté Multi Gammes", "multi@prefix.test",
              "JALTEST CV, JALTEST AGV, JALTEST OHW, JALTEST MARINE, "
              "JALTEST MHE"]],
        )
        self.assertEqual(sorted(self._codes(partner)),
                         ['agv', 'cv', 'marine', 'mhe', 'ohw'])

    def test_separators_and_duplicates_inside_one_cell(self):
        """Point-virgule, barre oblique, casse et répétition d'une gamme."""
        _wizard, partner = self._run_import(
            ["Entreprise", "Email", "Intérêts"],
            [["Sté Séparateurs", "sep@prefix.test",
              "jaltest cv ; JALTEST OHW / Jaltest CV"]],
        )
        self.assertEqual(sorted(self._codes(partner)), ['cv', 'ohw'],
                         "Une gamme répétée ne doit être liée qu'une fois.")

    def test_empty_cell_links_nothing(self):
        """Une cellule vide n'est pas une anomalie et ne lève rien."""
        _wizard, partner = self._run_import(
            ["Entreprise", "Email", "Intérêts"],
            [["Sté Sans Gamme", "vide@prefix.test", ""]],
        )
        self.assertFalse(partner.jaltest_interest_ids)


@tagged('post_install', '-at_install')
class TestNameFallsBackToContact(ProspectImportCase):
    """Entreprise vide : le nom est repris de « Nom complet ».

    55 lignes du premier fichier réel portaient la raison sociale dans la
    colonne « Nom Complet » avec « Entreprise » vide, et étaient rejetées en
    bloc. Elles portaient presque toutes les gammes exotiques du fichier.
    """

    def test_entreprise_filled_is_never_replaced(self):
        """Le repli ne doit toucher que les cellules vides."""
        wizard, partner = self._run_import(
            ["Entreprise", "Nom complet", "Email"],
            [["Garage Sekkat", "Rachid Sekkat", "sekkat@fallback.test"]],
        )
        self.assertEqual(wizard.created_count, 1)
        self.assertEqual(partner.name, "Garage Sekkat")
        self.assertEqual(partner.contact_full_name, "Rachid Sekkat")

    def test_entreprise_empty_falls_back_to_contact(self):
        wizard, partner = self._run_import(
            ["Entreprise", "Nom complet", "Email", "Intérêts"],
            [["", "AUTO DIAG SERVICE 77", "autodiag@fallback.test",
              "JALTEST CV, JALTEST MHE"]],
        )
        self.assertEqual(wizard.created_count, 1,
                         "La ligne ne doit plus être rejetée.")
        self.assertEqual(partner.name, "AUTO DIAG SERVICE 77")
        # « Nom complet » n'est pas vidé : si la valeur était bien une
        # personne, l'information reste lisible sur la fiche.
        self.assertEqual(partner.contact_full_name, "AUTO DIAG SERVICE 77")
        self.assertEqual(sorted(self._codes(partner)), ['cv', 'mhe'])

    def test_both_empty_is_still_rejected(self):
        wizard, partners = self._run_import(
            ["Entreprise", "Nom complet", "Email"],
            [["", "", "vide@fallback.test"],
             ["Garage Alami", "", "alami@fallback.test"]],
        )
        self.assertEqual(wizard.created_count, 1)
        self.assertEqual(wizard.rejected_count, 1)
        self.assertEqual(partners.name, "Garage Alami")

    def test_preview_flags_the_fallback_rows(self):
        """Le repli doit se voir avant confirmation, pas après."""
        wizard = self.env['commercial.prospect.import'].create({
            'file_data': self._xlsx(
                ["Entreprise", "Nom complet", "Email"],
                [["", "TANGER SERVICES", "tsl@fallback.test"],
                 ["Garage Idrissi", "Hicham Idrissi", "hi@fallback.test"]]),
            'file_name': "prospects.xlsx",
        })
        wizard.action_preview()
        self.assertIn("via Nom complet", wizard.preview_html)
        self.assertIn("TANGER SERVICES", wizard.preview_html)

    def test_file_without_an_entreprise_column_is_accepted(self):
        """Un fichier qui n'a que « Nom complet » reste importable."""
        wizard, partner = self._run_import(
            ["Nom complet", "Email"],
            [["LOGIC TRANSPORT", "logic@fallback.test"]],
        )
        self.assertEqual(wizard.created_count, 1)
        self.assertEqual(partner.name, "LOGIC TRANSPORT")


@tagged('post_install', '-at_install')
class TestTemplateMatchesAliases(TransactionCase):
    """Le modèle vierge et le lecteur d'en-têtes ne doivent jamais diverger.

    « Télécharger le modèle » produit TEMPLATE_HEADERS ; l'import relit ces
    en-têtes via HEADER_ALIASES. Rien dans le code ne relie les deux, donc
    renommer une colonne du modèle sans toucher aux alias donne un fichier
    fourni par nous que notre propre import refuse. C'est exactement la panne
    qui a motivé ces tests ; ces deux-là la rendent impossible plutôt que
    corrigée une fois.
    """

    def test_every_template_header_is_recognised(self):
        unknown = [header for header in TEMPLATE_HEADERS
                   if normalize(header) not in HEADER_ALIASES]
        self.assertFalse(
            unknown,
            "En-têtes du modèle absents de HEADER_ALIASES : %s. Le fichier "
            "téléchargé par l'utilisateur serait rejeté par notre import."
            % ", ".join(unknown))

    def test_no_two_template_headers_claim_the_same_field(self):
        """_map_headers est premier-arrivé : le doublon serait perdu en silence.

        Deux en-têtes du modèle pointant le même champ feraient tomber le
        second dans « Colonnes ignorées », colonne que l'utilisateur a pourtant
        remplie de bonne foi.
        """
        fields_seen = {}
        for header in TEMPLATE_HEADERS:
            field = HEADER_ALIASES.get(normalize(header))
            self.assertNotIn(
                field, fields_seen,
                "« %s » et « %s » visent tous deux %s : le second serait "
                "ignoré." % (fields_seen.get(field), header, field))
            fields_seen[field] = header
