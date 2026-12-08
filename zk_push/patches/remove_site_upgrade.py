# Copyright (c) 2026 Abdulrahman Aloqayli
# SPDX-License-Identifier: MIT

"""Upgrading from the site is gone: delete the ZK Push Update page and the files its upgrade agent
exchanged with this site. An agent still installed on the server then finds no request and does
nothing (README, Remove the upgrade agent)."""

import os

import frappe


def execute():
	frappe.delete_doc("Page", "zk-push-update", ignore_missing=True, force=True)
	for name in ("zk_push_upgrade_request.json", "zk_push_upgrade_status.json", "zk_push_upgrade.log"):
		path = frappe.get_site_path(name)
		if os.path.exists(path):
			os.remove(path)
