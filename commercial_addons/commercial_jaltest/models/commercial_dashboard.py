# Part of the Commercial Jaltest project.
import datetime
from dateutil.relativedelta import relativedelta
from odoo import api, fields, models

class CommercialDashboard(models.TransientModel):
    _name = 'commercial.dashboard'
    _description = "Tableaux de bord opérationnels"
    
    name = fields.Char(default="Tableau de bord")
    
    # Sales Dashboard
    missing_docs_count = fields.Integer(compute='_compute_sales_counts')
    pending_quotes_count = fields.Integer(compute='_compute_sales_counts')
    pending_invoices_count = fields.Integer(compute='_compute_sales_counts')
    pending_activations_count = fields.Integer(compute='_compute_sales_counts')
    upcoming_renewals_count = fields.Integer(compute='_compute_sales_counts')
    overdue_renewals_count = fields.Integer(compute='_compute_sales_counts')
    upcoming_demos_count = fields.Integer(compute='_compute_sales_counts')
    
    def _compute_sales_counts(self):
        today = fields.Date.context_today(self)
        Deal = self.env['commercial.deal']
        Quote = self.env['commercial.quotation']
        Licence = self.env['jaltest.equipment.licence']
        Demo = self.env['commercial.demo']
        
        for record in self:
            record.missing_docs_count = 0 # Cannot compute simply without specific queries, setting 0 for now
            record.pending_quotes_count = Quote.search_count([('state', '=', 'sent')])
            record.pending_invoices_count = Deal.search_count([('state', '=', 'signed'), ('invoice_pdf', '=', False)])
            record.pending_activations_count = Deal.search_count([('state', '=', 'signed')])
            record.upcoming_renewals_count = Licence.search_count([('expiry_date', '>=', today), ('expiry_date', '<=', today + relativedelta(days=30))])
            record.overdue_renewals_count = Licence.search_count([('expiry_date', '<', today)])
            record.upcoming_demos_count = Demo.search_count([('date_start', '>=', fields.Datetime.now())])

    # After-Sales Dashboard
    new_cases_count = fields.Integer(compute='_compute_sav_counts')
    my_cases_count = fields.Integer(compute='_compute_sav_counts')
    overdue_cases_count = fields.Integer(compute='_compute_sav_counts')
    today_cases_count = fields.Integer(compute='_compute_sav_counts')
    waiting_jaltest_count = fields.Integer(compute='_compute_sav_counts')
    pending_kb_count = fields.Integer(compute='_compute_sav_counts')
    
    def _compute_sav_counts(self):
        Case = self.env['commercial.support.case']
        today = fields.Date.context_today(self)
        for record in self:
            record.new_cases_count = Case.search_count([('status', '=', 'new')])
            record.my_cases_count = Case.search_count([('user_id', '=', self.env.user.id), ('status', 'not in', ['resolved', 'closed'])])
            record.overdue_cases_count = Case.search_count([('is_overdue', '=', True)])
            record.today_cases_count = Case.search_count([('next_action_date', '=', today)])
            record.waiting_jaltest_count = Case.search_count([('status', '=', 'waiting_jaltest')])
            record.pending_kb_count = Case.search_count([('reported_anomaly', 'ilike', 'KB Diagnostics requise'), ('status', 'not in', ['resolved', 'closed'])])
