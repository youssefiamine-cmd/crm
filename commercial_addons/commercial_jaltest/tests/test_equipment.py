# Part of the Commercial Jaltest project.
"""Équipement Jaltest : le compte affiché, les filtres d'expiration, la cascade.

Le compte est stocké et alimente la colonne de la liste ; l'expiration n'est
volontairement pas un champ, seulement des filtres — un « expiré » stocké
serait juste le jour de son écriture et faux le lendemain.
"""

from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestEquipment(TransactionCase):

    def setUp(self):
        super().setUp()
        self.partner = self.env['res.partner'].create({
            'name': "Garage Équipé",
            'is_company': True,
            'commercial_stage': 'contact',
        })

    def _add(self, count, days=30):
        return self.env['jaltest.equipment'].create([{
            'partner_id': self.partner.id,
            'product_ref': "JD-2024-%s" % index,
            'expiry_date': fields.Date.add(fields.Date.today(), days=days + index),
        } for index in range(count)])

    def test_count_is_zero_without_equipment(self):
        self.assertEqual(self.partner.equipment_count, 0)

    def test_count_follows_the_lines(self):
        self._add(3)
        self.assertEqual(self.partner.equipment_count, 3)
        self.partner.equipment_ids[0].unlink()
        self.assertEqual(self.partner.equipment_count, 2,
                         "Le compte doit suivre une suppression de ligne.")

    def test_order_is_soonest_expiry_first(self):
        self._add(3)
        dates = self.partner.equipment_ids.mapped('expiry_date')
        self.assertEqual(dates, sorted(dates))

    def test_equipment_without_expiry_sorts_last(self):
        self._add(2)
        undated = self.env['jaltest.equipment'].create({
            'partner_id': self.partner.id, 'product_ref': "JD-NODATE"})
        self.assertEqual(self.partner.equipment_ids[-1], undated,
                         "Postgres range les NULL en dernier sur un tri ASC.")

    def test_deleting_the_partner_takes_its_equipment(self):
        self._add(3)
        equipment = self.partner.equipment_ids
        self.partner.unlink()
        self.assertFalse(equipment.exists(),
                         "ondelete='cascade' : pas d'équipement orphelin.")

    # ------------------------------------------------------------------
    # Filtres d'expiration — le domaine traverse la relation, sans champ
    # ------------------------------------------------------------------
    def test_expired_filter_finds_the_right_partners(self):
        yesterday = fields.Date.today() - timedelta(days=1)
        self.env['jaltest.equipment'].create({
            'partner_id': self.partner.id,
            'product_ref': "JD-OLD", 'expiry_date': yesterday})
        fresh = self.env['res.partner'].create({
            'name': "Garage À Jour", 'commercial_stage': 'contact'})
        self.env['jaltest.equipment'].create({
            'partner_id': fresh.id, 'product_ref': "JD-OK",
            'expiry_date': fields.Date.add(fields.Date.today(), days=90)})

        found = self.env['res.partner'].search([
            ('equipment_ids.expiry_date', '<', fields.Date.today())])
        self.assertIn(self.partner, found)
        self.assertNotIn(fresh, found)

    def test_expiring_soon_filter_excludes_already_expired(self):
        soon = self.env['res.partner'].create({
            'name': "Garage Bientôt", 'commercial_stage': 'contact'})
        self.env['jaltest.equipment'].create({
            'partner_id': soon.id, 'product_ref': "JD-SOON",
            'expiry_date': fields.Date.add(fields.Date.today(), days=30)})
        self.env['jaltest.equipment'].create({
            'partner_id': self.partner.id, 'product_ref': "JD-GONE",
            'expiry_date': fields.Date.today() - timedelta(days=10)})

        window = self.env['res.partner'].search([
            ('equipment_ids.expiry_date', '>=', fields.Date.today()),
            ('equipment_ids.expiry_date', '<',
             fields.Date.add(fields.Date.today(), days=60))])
        self.assertIn(soon, window)
        self.assertNotIn(self.partner, window,
                         "Déjà expiré n'est pas « expire bientôt ».")

    # ------------------------------------------------------------------
    # Reflet sur le dossier
    # ------------------------------------------------------------------
    def test_deal_mirrors_partner_equipment(self):
        self._add(2)
        deal = self.env['commercial.deal'].create({'partner_id': self.partner.id})
        self.assertEqual(len(deal.equipment_ids), 2)
        self.assertEqual(deal.equipment_count, 2)


@tagged('post_install', '-at_install')
class TestEquipmentRights(TransactionCase):
    """Un commercial saisit et corrige son propre équipement.

    Différence assumée avec jaltest.interest, catalogue partagé en lecture
    seule : ici l'ACL accorde write et unlink. Tester en admin ne prouverait
    rien — même leçon que pour les droits sur res.partner.
    """

    def setUp(self):
        super().setUp()
        self.user = self.env['res.users'].create({
            'name': "Commercial Équipement",
            'login': "commercial_equipment_test",
            'group_ids': [(6, 0, [
                self.env.ref('commercial_jaltest.group_commercial_user').id,
                self.env.ref('base.group_partner_manager').id,
            ])],
        })
        self.partner = self.env['res.partner'].create({
            'name': "Garage Droits", 'is_company': True,
            'commercial_stage': 'contact'})

    def test_salesperson_can_create_edit_and_delete(self):
        equipment = self.env['jaltest.equipment'].with_user(self.user).create({
            'partner_id': self.partner.id, 'product_ref': "JD-RIGHTS"})
        equipment.write({'serial_number': "SN-1"})
        self.assertEqual(equipment.serial_number, "SN-1")
        equipment.unlink()
        self.assertFalse(equipment.exists())

    def test_salesperson_cannot_rename_the_interest_catalogue(self):
        """Contraste volontaire : le catalogue reste en lecture seule."""
        interest = self.env.ref('commercial_jaltest.interest_cv')
        with self.assertRaises(AccessError):
            interest.with_user(self.user).write({'name': "CV renommé"})


@tagged('post_install', '-at_install')
class TestDealContactFullName(TransactionCase):
    """Le nom complet est recopié du prospect, puis appartient au dossier."""

    def setUp(self):
        super().setUp()
        self.partner = self.env['res.partner'].create({
            'name': "Garage Sekkat",
            'is_company': True,
            'commercial_stage': 'contact',
            'contact_full_name': "Rachid Sekkat",
        })

    def test_it_fills_on_create(self):
        """La conversion crée le dossier sans formulaire : un onchange seul
        laisserait le champ vide, d'où compute + store + precompute."""
        deal = self.env['commercial.deal'].create({'partner_id': self.partner.id})
        self.assertEqual(deal.contact_full_name, "Rachid Sekkat")

    def test_an_edit_survives(self):
        deal = self.env['commercial.deal'].create({'partner_id': self.partner.id})
        deal.contact_full_name = "R. Sekkat (direction)"
        deal.invalidate_recordset()
        self.assertEqual(deal.contact_full_name, "R. Sekkat (direction)",
                         "Une correction propre au dossier ne doit pas être "
                         "réécrite par le calcul.")

    def test_editing_the_deal_does_not_touch_the_prospect(self):
        deal = self.env['commercial.deal'].create({'partner_id': self.partner.id})
        deal.contact_full_name = "R. Sekkat (direction)"
        self.assertEqual(self.partner.contact_full_name, "Rachid Sekkat",
                         "Le champ est une copie, pas un related.")

    def test_a_partner_without_a_full_name_leaves_it_empty(self):
        bare = self.env['res.partner'].create({
            'name': "Garage Sans Nom", 'commercial_stage': 'contact'})
        deal = self.env['commercial.deal'].create({'partner_id': bare.id})
        self.assertFalse(deal.contact_full_name)
