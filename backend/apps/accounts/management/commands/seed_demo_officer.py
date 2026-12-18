"""Management command to seed a demo officer account for local development."""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

User = get_user_model()


class Command(BaseCommand):
    help = 'Create or update the local development demo officer account.'

    def add_arguments(self, parser):
        parser.add_argument('--email', default='officer.tan@verishield.gov')
        parser.add_argument('--password', default='VeriShield@2026')
        parser.add_argument('--full-name', default='Officer Tan')

    def handle(self, *args, **options):
        email = options['email'].strip().lower()
        password = options['password']
        full_name = options['full_name'].strip()

        user, created = User.objects.get_or_create(
            email=email,
            defaults={
                'full_name': full_name,
                'designation': 'Senior Immigration Screening Officer',
                'checkpoint': 'Terminal 3 — International Arrivals',
                'badge_number': 'VS-BDR-4108',
            },
        )
        if created:
            user.set_password(password)
            user.save(update_fields=['password'])
            self.stdout.write(self.style.SUCCESS(f'Created demo officer account: {email}'))
        else:
            self.stdout.write(self.style.WARNING(f'Demo officer account already exists: {email}'))
