import secrets
from datetime import date, timedelta

import click

from .extensions import db
from .models import STATUSES, WORK_MODES, ActivityLog, Interview, JobApplication, User, utcnow


def register_commands(app):
    @app.cli.command("seed-demo")
    @click.option("--email", default="demo@example.test", show_default=True)
    @click.option(
        "--password",
        envvar="DEMO_PASSWORD",
        help="Optional password; otherwise generated and printed once.",
    )
    def seed_demo(email, password):
        """Create a fictional, isolated portfolio workspace. Never replaces an existing user."""
        email = email.strip().lower()
        from .auth import validate_identity

        password = password or secrets.token_urlsafe(18)
        error = validate_identity("Alex Morgan", email, password)
        if error:
            raise click.ClickException(error)
        if db.session.scalar(db.select(User).where(User.email == email)):
            raise click.ClickException("That user already exists. No data was changed.")
        user = User(
            name="Alex Morgan",
            email=email,
            headline="Graduate software engineer · Building what comes next",
        )
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
        companies = [
            "Orbit Labs",
            "Northstar Systems",
            "Linear Grove",
            "Cloudhaven",
            "Meridian Works",
            "Atlas Studio",
            "Pixel Harbor",
            "Evergreen Tech",
        ]
        roles = [
            "Software Engineer",
            "Python Developer",
            "Backend Engineer",
            "Full Stack Developer",
            "Graduate Engineer",
            "Frontend Developer",
        ]
        jobs = []
        for index in range(28):
            job = JobApplication(
                user_id=user.id,
                company=companies[index % len(companies)],
                job_title=roles[index % len(roles)],
                location=["Bengaluru", "Hyderabad", "Pune", "Remote"][index % 4],
                work_mode=WORK_MODES[index % 3],
                expected_salary="₹6–10 LPA",
                application_date=date.today() - timedelta(days=index * 4),
                deadline=date.today() + timedelta(days=2) if index % 8 == 0 else None,
                status=STATUSES[index % len(STATUSES)],
                application_url="https://example.com/careers",
                description="Fictional role for demonstration: build reliable APIs, collaborate with designers, and write maintainable tests.",
                notes="Portfolio sample data only. Review the team, role, and growth opportunities.",
                recruiter_contact="recruiter@example.test",
            )
            db.session.add(job)
            jobs.append(job)
        db.session.flush()
        for index in range(3):
            db.session.add(
                Interview(
                    user_id=user.id,
                    application_id=jobs[index].id,
                    title=["Technical conversation", "System design round", "Team introduction"][
                        index
                    ],
                    scheduled_at=(utcnow() + timedelta(days=index + 1)).replace(
                        hour=10, minute=30, second=0, microsecond=0
                    ),
                    duration_minutes=60,
                    location="Video call — link to be confirmed",
                    preparation_notes="Review Python fundamentals, explain the CareerTrack architecture, and prepare two questions for the team.",
                )
            )
        db.session.add(
            ActivityLog(
                user_id=user.id,
                action="workspace.seeded",
                message="Created a fictional demo workspace with 28 applications and 3 interviews.",
            )
        )
        db.session.commit()
        click.echo(f"Demo created: {email}\nPassword (save locally, do not commit): {password}")
