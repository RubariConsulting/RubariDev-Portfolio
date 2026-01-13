# churchops/routes/main.py

from flask import Blueprint, redirect, url_for

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    """
    Default landing page.
    Right now, redirect to the Collections dashboard.
    Adjust the target endpoint if you rename the function in collections.py.
    """
    # collections_bp = Blueprint("collections", __name__)
    # @collections_bp.route("/collections/summary")
    # def collections_summary_page(): ...
    return redirect(url_for("collections.collections_summary_page"))