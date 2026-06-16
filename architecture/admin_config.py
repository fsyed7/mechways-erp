from contextlib import suppress

from django.contrib import admin
from django.contrib.admin.sites import NotRegistered
from django.contrib.auth.models import Permission

from architecture.permissions import is_system_admin


def _unregister(*models):
    for model in models:
        with suppress(NotRegistered):
            admin.site.unregister(model)


def _register(model, model_admin=None):
    with suppress(admin.sites.AlreadyRegistered):
        admin.site.register(model, model_admin)


def configure_mechways_admin():
    admin.site.site_title = 'Mechways System Administration'
    admin.site.site_header = 'Mechways System Admin'
    admin.site.index_title = 'Developer and system configuration area'

    def has_permission(request):
        return is_system_admin(request.user)

    admin.site.has_permission = has_permission

    from analytics.models import IncomeStat
    from analytics.models import IncomeStatSnapshot
    from analytics.models import RequestStat
    from crm.models import ClientType
    from crm.models import ClosingReason
    from crm.models import Contact
    from crm.models import CrmEmail
    from crm.models import Industry
    from crm.models import Lead
    from crm.models import LeadSource
    from crm.models import Product
    from crm.models import Rate
    from crm.models import Request
    from crm.models import Shipment
    from crm.models import Tag as CrmTag
    from crm.models.product import ProductCategory
    from help.models import Page
    from massmail.models import EmailAccount
    from massmail.models import EmlAccountsQueue
    from massmail.models import EmlMessage
    from massmail.models import MailingOut
    from massmail.models import MassContact
    from massmail.models import Signature
    from quality.models import TransactionQualityEvent
    from quality.models import TransactionQualitySignal
    from settings.models import PublicEmailDomain
    from settings.models import MassmailSettings
    from settings.models import StopPhrase
    from tasks.models import Memo
    from tasks.models import Project
    from tasks.models import ProjectStage
    from tasks.models import Resolution
    from tasks.models import Tag as TaskTag
    from voip.models import Connection

    _unregister(
        IncomeStat,
        IncomeStatSnapshot,
        RequestStat,
        ClientType,
        ClosingReason,
        Contact,
        CrmEmail,
        Industry,
        Lead,
        LeadSource,
        Product,
        ProductCategory,
        Rate,
        Request,
        Shipment,
        CrmTag,
        Page,
        EmailAccount,
        EmlAccountsQueue,
        EmlMessage,
        MailingOut,
        MassContact,
        Signature,
        TransactionQualityEvent,
        TransactionQualitySignal,
        PublicEmailDomain,
        MassmailSettings,
        StopPhrase,
        Memo,
        Project,
        ProjectStage,
        Resolution,
        TaskTag,
        Connection,
    )
    _register(Permission)
