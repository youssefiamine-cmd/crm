# Part of the Commercial Jaltest project.
"""Le catalogue produit Jaltest, et son lien avec l'équipement.

Le point délicat n'est pas le catalogue, c'est la référence de la ligne
d'équipement : elle doit rester saisissable. Une licence ou un câble portent
la référence du catalogue, mais l'interface Jaltest a une référence propre à
chaque exemplaire, tapée à la main. D'où un onchange qui PROPOSE, et un champ
qui reste un simple Char.

C'est aussi pour cela que ce n'est pas un related, même stocké avec
readonly=False : un related est un champ calculé (orm/fields.py:632) dont la
dépendance est le chemin lui-même (:579), donc l'ORM le recalculerait à chaque
changement de product_id et écraserait la saisie sans rien dire.
"""

from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import Form, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestJaltestProductCatalogue(TransactionCase):

    def setUp(self):
        super().setUp()
        self.partner = self.env['res.partner'].create({
            'name': "Garage Catalogue",
            'is_company': True,
            'commercial_stage': 'contact',
        })
        self.product = self.env['jaltest.product'].create({
            'name': "Interface Jaltest Link 2.0",
            'default_code': "JAL-DEV-LINK2-TEST",
        })

    def _line(self, **values):
        """Une ligne enregistrée. product_ref est required : jamais vide ici.

        C'est précisément pourquoi l'onchange se teste avec Form et non avec
        create() — dans le formulaire le champ est encore vide, l'enregistrement
        n'existe pas, et c'est là que la proposition doit se faire.
        """
        base = {'partner_id': self.partner.id, 'product_ref': "REF-SAISIE"}
        base.update(values)
        return self.env['jaltest.equipment'].create(base)

    def _form(self):
        return Form(self.env['jaltest.equipment'],
                    view='commercial_jaltest.view_jaltest_equipment_form')

    # ------------------------------------------------------------------
    # L'onchange propose, il n'impose pas
    # ------------------------------------------------------------------
    def test_onchange_fills_an_empty_reference(self):
        with self._form() as form:
            form.partner_id = self.partner
            form.product_id = self.product

            self.assertEqual(form.product_ref, "JAL-DEV-LINK2-TEST")
            self.assertEqual(form.product_name, "Interface Jaltest Link 2.0")

    def test_onchange_never_overwrites_a_typed_reference(self):
        """Le cas de l'interface : référence propre à l'exemplaire."""
        with self._form() as form:
            form.partner_id = self.partner
            form.product_ref = "BOÎTIER-00417"
            form.product_id = self.product

            self.assertEqual(
                form.product_ref, "BOÎTIER-00417",
                "Une référence saisie à la main ne doit jamais être écrasée.")

    def test_onchange_replayed_keeps_the_typed_reference(self):
        """Changer de produit rejoue l'onchange : la saisie doit survivre."""
        other = self.env['jaltest.product'].create({
            'name': "Câble OBD 16 broches", 'default_code': "JAL-CAB-TEST"})

        with self._form() as form:
            form.partner_id = self.partner
            form.product_id = self.product
            self.assertEqual(form.product_ref, "JAL-DEV-LINK2-TEST")

            form.product_ref = "BOÎTIER-00417"
            form.product_id = other

            self.assertEqual(
                form.product_ref, "BOÎTIER-00417",
                "Rejouer l'onchange ne doit pas effacer la référence saisie.")

    def test_the_form_saves_what_the_onchange_proposed(self):
        with self._form() as form:
            form.partner_id = self.partner
            form.product_id = self.product
        line = form.record

        self.assertEqual(line.product_ref, "JAL-DEV-LINK2-TEST")
        self.assertEqual(line.product_id, self.product)

    def test_the_reference_stays_a_plain_char(self):
        """Ni related, ni calculé : sinon l'ORM reprendrait la main."""
        field = self.env['jaltest.equipment']._fields['product_ref']
        self.assertEqual(field.type, 'char')
        self.assertFalse(field.related)
        self.assertFalse(field.compute)
        self.assertTrue(field.store)

    # ------------------------------------------------------------------
    # L'exemplaire garde ce qui lui appartient
    # ------------------------------------------------------------------
    def test_two_lines_of_one_product_keep_their_own_serial_and_expiry(self):
        first = self._line(product_id=self.product.id,
                           product_ref=self.product.default_code,
                           serial_number="SN-0001",
                           expiry_date=fields.Date.today())
        second = self._line(product_id=self.product.id,
                            product_ref=self.product.default_code,
                            serial_number="SN-0002",
                            expiry_date=fields.Date.add(fields.Date.today(), days=365))

        self.assertEqual(first.product_id, second.product_id)
        self.assertEqual(first.product_ref, second.product_ref,
                         "La référence vient bien du même produit…")
        self.assertNotEqual(first.serial_number, second.serial_number,
                            "…mais le numéro de série appartient à l'exemplaire.")
        self.assertNotEqual(first.expiry_date, second.expiry_date,
                            "…et la date d'expiration aussi.")

    # ------------------------------------------------------------------
    # Le catalogue : archiver, jamais supprimer
    # ------------------------------------------------------------------
    def test_archiving_a_product_keeps_the_equipment_line(self):
        line = self._line(product_id=self.product.id,
                          product_ref=self.product.default_code)

        self.product.active = False

        self.assertTrue(line.exists())
        self.assertEqual(line.product_id, self.product,
                         "Un produit archivé reste lisible sur le matériel posé.")
        self.assertEqual(line.product_ref, "JAL-DEV-LINK2-TEST")

    def test_the_reference_is_unique_in_the_catalogue(self):
        from psycopg2 import IntegrityError
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self.env['jaltest.product'].create({
                'name': "Doublon", 'default_code': "JAL-DEV-LINK2-TEST"})

    def test_the_catalogue_carries_no_price(self):
        """Pas de prix à masquer : il n'y en a pas."""
        names = set(self.env['jaltest.product']._fields)
        for banned in ('list_price', 'standard_price', 'lst_price', 'price'):
            self.assertNotIn(banned, names)

    def test_the_four_seeded_products_are_present(self):
        seeded = [
            ('commercial_jaltest.product_lic_truck', 'JAL-LIC-TRUCK'),
            ('commercial_jaltest.product_dev_link2', 'JAL-DEV-LINK2'),
            ('commercial_jaltest.product_cab_obd16', 'JAL-CAB-OBD16'),
            ('commercial_jaltest.product_form_1j', 'JAL-FORM-1J'),
        ]
        for xmlid, code in seeded:
            product = self.env.ref(xmlid)
            self.assertEqual(product.default_code, code)
            self.assertTrue(product.active)

    # ------------------------------------------------------------------
    # Droits : le commercial lit le catalogue, il ne le réécrit pas
    # ------------------------------------------------------------------
    def test_a_salesperson_cannot_edit_the_catalogue(self):
        user = self.env['res.users'].create({
            'name': "Commercial Catalogue",
            'login': "catalogue_user",
            'group_ids': [(6, 0, [
                self.env.ref('commercial_jaltest.group_commercial_user').id,
                self.env.ref('base.group_partner_manager').id,
            ])],
        })
        as_user = self.product.with_user(user)
        self.assertEqual(as_user.default_code, "JAL-DEV-LINK2-TEST")
        with self.assertRaises(AccessError):
            as_user.name = "Renommé depuis un import"
