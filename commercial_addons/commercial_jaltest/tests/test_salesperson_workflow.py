# Part of the Commercial Jaltest project.
"""Le parcours documenté, joué par un vrai commercial et rien d'autre.

Tous les autres tests tournent en administrateur, qui est membre du groupe
Responsable (commercial_security.xml) et possède en plus le gestionnaire de
contacts. Ils passent donc que les droits soient corrects ou non — et c'est
exactement ce qui a laissé passer le fait qu'un commercial ne pouvait ni
importer, ni qualifier, ni convertir : base.group_user n'a sur res.partner que
r=1 w=0 c=0 u=0.

Ce test attribue UNIQUEMENT group_commercial_user, tel que le décrit l'étape 4
du déploiement dans HANDOVER.md, et rejoue import -> qualification ->
conversion. Il échoue en AccessError sans l'ACL res.partner du module.
"""

import base64
import io

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

try:
    from openpyxl import Workbook
except ImportError:  # pragma: no cover
    Workbook = None


@tagged('post_install', '-at_install')
class TestSalespersonCanRunTheWorkflow(TransactionCase):

    def setUp(self):
        super().setUp()
        # Le groupe du module, et lui seul : c'est tout ce que le déploiement
        # attribue à un commercial.
        group = self.env.ref('commercial_jaltest.group_commercial_user')
        self.salesperson = self.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': "Commercial Seul",
                'login': "commercial_seul_jaltest",
                'group_ids': [(6, 0, [group.id])],
            })

    def _xlsx(self, rows):
        """Un classeur portant exactement les en-têtes du modèle."""
        workbook = Workbook()
        sheet = workbook.active
        sheet.append([
            "Nom", "Email", "Téléphone", "Date",
            "Type / Réseau social", "Pays", "Type licence Jaltest", "Statut",
        ])
        for row in rows:
            sheet.append(row)
        stream = io.BytesIO()
        workbook.save(stream)
        return base64.b64encode(stream.getvalue())

    def test_salesperson_walks_import_qualify_convert(self):
        if Workbook is None:
            self.skipTest("openpyxl absent : l'import ne peut pas être joué.")

        env = self.env(user=self.salesperson)

        # --- Étape 1 : import -------------------------------------------
        wizard = env['commercial.prospect.import'].create({
            'file_data': self._xlsx([
                ["Alpha Transport", "alpha@example.com", "0600000001", "",
                 "LinkedIn", "Maroc", "", "Intéressé"],
                ["Beta Logistique", "beta@example.com", "0600000002", "",
                 "Facebook", "Maroc", "", "À qualifier"],
            ]),
            'file_name': "prospects.xlsx",
        })
        wizard.action_preview()
        self.assertEqual(wizard.valid_count, 2,
                         "Les deux lignes doivent être valides.")
        wizard.action_import()
        self.assertEqual(wizard.created_count, 2,
                         "L'import doit avoir écrit les deux prospects.")

        partners = env['res.partner'].search([
            ('import_batch', '=', wizard.import_batch)])
        self.assertEqual(len(partners), 2)

        # --- Étape 2 : qualification ------------------------------------
        beta = partners.filtered(lambda p: p.name == "Beta Logistique")
        beta.prospect_status = 'interested'
        self.assertEqual(beta.prospect_status, 'interested',
                         "Le commercial doit pouvoir corriger un statut.")

        # --- Étape 3 : conversion ---------------------------------------
        partners.action_convert_to_contact()

        deals = env['commercial.deal'].search([('partner_id', 'in', partners.ids)])
        self.assertEqual(len(deals), 2,
                         "Chaque prospect intéressé doit avoir son dossier.")
        self.assertEqual(set(partners.mapped('commercial_stage')), {'contact'})

    def test_salesperson_cannot_touch_a_partner_outside_the_pipeline(self):
        """La contrepartie : l'ACL ne doit pas ouvrir toute la base.

        commercial_stage n'a délibérément pas de valeur par défaut, donc un
        fournisseur, un contact d'employé ou la société elle-même n'en portent
        aucune et restent hors de portée.
        """
        # Pas de supplier_rank ici : ce champ vient du module product, absent
        # du depends de ce module. Le test ne passait que parce que la base de
        # travail avait Ventes installé — sur une base neuve il levait
        # « Invalid field 'supplier_rank' in 'res.partner' ». Ce qui compte
        # n'est pas que le partenaire soit un fournisseur, mais qu'il n'ait
        # aucun commercial_stage.
        outsider = self.env['res.partner'].create({
            'name': "Partenaire Hors Pipeline",
        })
        self.assertFalse(outsider.commercial_stage)

        with self.assertRaises(
                AccessError,
                msg="Un commercial ne doit pas pouvoir modifier un partenaire "
                    "étranger au pipeline."):
            outsider.with_user(self.salesperson).write({'name': "Renommé"})
