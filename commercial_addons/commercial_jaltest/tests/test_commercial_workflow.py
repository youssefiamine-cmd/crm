# Part of the Commercial Jaltest project.

from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.exceptions import ValidationError, AccessError, UserError

@tagged('post_install', '-at_install', 'commercial_jaltest')
class TestCommercialWorkflow(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super(TestCommercialWorkflow, cls).setUpClass()
        
        # Test Users
        cls.sales_user = cls.env['res.users'].create({
            'name': "Test Sales",
            'login': "test_sales",
            'groups_id': [(6, 0, [cls.env.ref('commercial_jaltest.group_commercial_sales').id])]
        })
        
        cls.sav_user = cls.env['res.users'].create({
            'name': "Test SAV",
            'login': "test_sav",
            'groups_id': [(6, 0, [cls.env.ref('commercial_jaltest.group_commercial_aftersales').id])]
        })

        # Test Data
        cls.partner = cls.env['res.partner'].create({'name': 'Test Client'})
        
        # Products
        cls.product_standard = cls.env['jaltest.product'].create({
            'name': 'Standard Product',
            'list_price': 100.0,
            'requires_kb_setup': False
        })
        
        cls.product_kb = cls.env['jaltest.product'].create({
            'name': 'KB Product',
            'list_price': 200.0,
            'requires_kb_setup': True
        })

    def test_01_quotation_immutability(self):
        """Un devis accepté ne peut être ni modifié ni supprimé."""
        deal = self.env['commercial.deal'].with_user(self.sales_user).create({
            'partner_id': self.partner.id,
            'name': 'Test Deal Immutability'
        })
        
        quote = self.env['commercial.quotation'].with_user(self.sales_user).create({
            'deal_id': deal.id,
            'partner_id': self.partner.id,
            'state': 'draft',
            'line_ids': [(0, 0, {
                'product_id': self.product_standard.id,
                'name': self.product_standard.name,
                'quantity': 1,
                'price_unit': self.product_standard.list_price
            })]
        })
        
        quote.state = 'accepted'
        
        # Tentative de modification d'une ligne
        with self.assertRaises(ValidationError):
            quote.line_ids[0].quantity = 2
            
        # Tentative de suppression d'une ligne
        with self.assertRaises(ValidationError):
            quote.line_ids[0].unlink()
            
        # Tentative de suppression du devis complet
        with self.assertRaises(ValidationError):
            quote.unlink()
            
    def test_02_sav_cannot_mutate_quote(self):
        """Un utilisateur SAV ne peut pas modifier un devis ou un dossier (AccessError)."""
        deal = self.env['commercial.deal'].with_user(self.sales_user).create({
            'partner_id': self.partner.id,
            'name': 'Test SAV Access'
        })
        
        with self.assertRaises(AccessError):
            deal.with_user(self.sav_user).write({'name': 'Hacked Name'})

    def test_03_kb_diagnostics_validation(self):
        """Le bon de commande est bloqué si le KB form manque pour un produit KB."""
        deal = self.env['commercial.deal'].with_user(self.sales_user).create({
            'partner_id': self.partner.id,
            'name': 'Test KB Validation'
        })
        
        quote = self.env['commercial.quotation'].with_user(self.sales_user).create({
            'deal_id': deal.id,
            'partner_id': self.partner.id,
            'state': 'accepted',
            'line_ids': [(0, 0, {
                'product_id': self.product_kb.id,
                'name': self.product_kb.name,
                'quantity': 1,
                'price_unit': self.product_kb.list_price
            })]
        })
        
        # Adding a signed quotation document
        self.env['commercial.document'].create({
            'deal_id': deal.id,
            'document_type': 'signed_quotation',
            'status': 'valid'
        })
        
        # Cannot move to signed without KB form
        with self.assertRaises(UserError): # Using UserError from general context (assuming Odoo catches ValidationError or UserError)
            deal.state = 'signed'

    def test_04_support_case_resolution(self):
        """Clôturer un cas de support sans résolution échoue."""
        case = self.env['commercial.support.case'].with_user(self.sav_user).create({
            'partner_id': self.partner.id,
            'reported_anomaly': 'Panne',
            'status': 'in_progress'
        })
        
        with self.assertRaises(ValidationError):
            case.status = 'closed'
            
        # Avec résolution, ça passe
        case.resolution = 'Réparé via TeamViewer'
        case.status = 'closed'
        self.assertEqual(case.status, 'closed')
