"""User management service — CRUD for users, roles, menus, and permissions."""
from app.extensions import db
from app.models.user import User, Role, Menu, RolePermission, UserSubCommittee
from app.utils.security import is_strong_password
from app.utils.audit import log_action
from app.constants import (
    ACTION_CREATE,
    ACTION_UPDATE,
    ACTION_SOFT_DELETE,
    ACTION_RESTORE,
    ROLE_SUPER_ADMIN,
)
from app.exceptions import ValidationError, NotFoundError, ConflictError, ForbiddenError


class UserService:
    """CRUD operations for users and roles with business-rule enforcement."""

    # ── Users ────────────────────────────────────────────────
    @staticmethod
    def create_user(data: dict) -> User:
        """Create a new user. `data` keys: username, email, full_name, phone,
        password, role_id, sub_committee_ids (list), force_password_reset."""
        # Uniqueness
        if User.query.filter_by(username=data["username"], is_deleted=False).first():
            raise ConflictError("Username already exists.")
        if User.query.filter_by(email=data["email"].lower(), is_deleted=False).first():
            raise ConflictError("Email already registered.")

        # Password strength
        ok, reason = is_strong_password(data["password"])
        if not ok:
            raise ValidationError(reason)

        # Role exists
        role = Role.query.get(data["role_id"])
        if not role or role.is_deleted:
            raise ValidationError("Invalid role.")

        user = User(
            username=data["username"].strip(),
            email=data["email"].strip().lower(),
            full_name=data["full_name"].strip(),
            phone=data.get("phone", "").strip() or None,
            role_id=role.id,
            is_active=data.get("is_active", True),
            force_password_reset=data.get("force_password_reset", True),
        )
        user.set_password(data["password"])
        db.session.add(user)
        db.session.flush()  # get user.id for sub-committee assignment

        # Sub-committee scope
        for sc_id in data.get("sub_committee_ids", []):
            db.session.add(UserSubCommittee(user_id=user.id, sub_committee_id=sc_id))

        log_action(ACTION_CREATE, "user", user.id, new_values={
            "username": user.username, "email": user.email,
            "role": role.name, "is_active": user.is_active,
        })
        db.session.commit()
        return user

    @staticmethod
    def update_user(user_id: int, data: dict, editor_id: int) -> User:
        user = User.query.get(user_id)
        if not user or user.is_deleted:
            raise NotFoundError("User not found.")

        old_values = {
            "full_name": user.full_name, "email": user.email,
            "phone": user.phone, "role_id": user.role_id,
            "is_active": user.is_active,
        }

        # Prevent deactivating the last Super Admin
        if "is_active" in data and not data["is_active"]:
            if user.role and user.role.name == ROLE_SUPER_ADMIN:
                active_admins = User.query.join(Role).filter(
                    Role.name == ROLE_SUPER_ADMIN,
                    User.is_active == True,  # noqa: E712
                    User.is_deleted == False,  # noqa: E712
                    User.id != user.id,
                ).count()
                if active_admins == 0:
                    raise ForbiddenError("Cannot deactivate the last Super Admin.")

        # Prevent self-role-change
        if "role_id" in data and data["role_id"] != user.role_id and user.id == editor_id:
            raise ForbiddenError("You cannot change your own role.")

        # Apply updates (allowlisted fields only)
        allowed = {"full_name", "email", "phone", "role_id", "is_active", "force_password_reset"}
        for key in allowed:
            if key in data:
                value = data[key]
                if key == "email":
                    value = value.strip().lower()
                    if value != user.email:
                        existing = User.query.filter(
                            User.email == value, User.id != user.id, User.is_deleted == False  # noqa: E712
                        ).first()
                        if existing:
                            raise ConflictError("Email already registered.")
                setattr(user, key, value)

        # Sub-committee scope update
        if "sub_committee_ids" in data:
            UserSubCommittee.query.filter_by(user_id=user.id).delete()
            for sc_id in data["sub_committee_ids"]:
                db.session.add(UserSubCommittee(user_id=user.id, sub_committee_id=sc_id))

        user.bump_version()
        new_values = {
            "full_name": user.full_name, "email": user.email,
            "phone": user.phone, "role_id": user.role_id,
            "is_active": user.is_active,
        }
        log_action(ACTION_UPDATE, "user", user.id, old_values=old_values, new_values=new_values)
        db.session.commit()
        return user

    @staticmethod
    def deactivate_user(user_id: int, editor_id: int) -> User:
        user = User.query.get(user_id)
        if not user or user.is_deleted:
            raise NotFoundError("User not found.")
        if user.id == editor_id:
            raise ForbiddenError("You cannot deactivate your own account.")
        if user.role and user.role.name == ROLE_SUPER_ADMIN:
            active_admins = User.query.join(Role).filter(
                Role.name == ROLE_SUPER_ADMIN,
                User.is_active == True,  # noqa: E712
                User.is_deleted == False,  # noqa: E712
                User.id != user.id,
            ).count()
            if active_admins == 0:
                raise ForbiddenError("Cannot deactivate the last Super Admin.")

        user.is_active = False
        user.bump_version()
        log_action(ACTION_SOFT_DELETE, "user", user.id)
        db.session.commit()
        return user

    # ── Roles ────────────────────────────────────────────────
    @staticmethod
    def create_role(data: dict) -> Role:
        if Role.query.filter_by(name=data["name"], is_deleted=False).first():
            raise ConflictError("Role name already exists.")
        role = Role(
            name=data["name"].strip(),
            description=data.get("description", "").strip() or None,
        )
        db.session.add(role)
        db.session.flush()

        # Attach permissions
        for perm_data in data.get("permissions", []):
            rp = RolePermission(
                role_id=role.id,
                menu_id=perm_data["menu_id"],
                can_view=perm_data.get("can_view", False),
                can_add=perm_data.get("can_add", False),
                can_edit=perm_data.get("can_edit", False),
                can_delete=perm_data.get("can_delete", False),
                can_export=perm_data.get("can_export", False),
                can_print=perm_data.get("can_print", False),
            )
            db.session.add(rp)

        log_action(ACTION_CREATE, "role", role.id, new_values={"name": role.name})
        db.session.commit()
        return role

    @staticmethod
    def update_role(role_id: int, data: dict) -> Role:
        role = Role.query.get(role_id)
        if not role or role.is_deleted:
            raise NotFoundError("Role not found.")
        if role.is_system and "name" in data and data["name"] != role.name:
            raise ForbiddenError("Cannot rename a system role.")

        old_name = role.name
        if "name" in data:
            existing = Role.query.filter(
                Role.name == data["name"], Role.id != role.id, Role.is_deleted == False  # noqa: E712
            ).first()
            if existing:
                raise ConflictError("Role name already exists.")
            role.name = data["name"].strip()
        if "description" in data:
            role.description = data["description"].strip() or None

        # Update permissions
        if "permissions" in data:
            RolePermission.query.filter_by(role_id=role.id).delete()
            for perm_data in data["permissions"]:
                rp = RolePermission(
                    role_id=role.id,
                    menu_id=perm_data["menu_id"],
                    can_view=perm_data.get("can_view", False),
                    can_add=perm_data.get("can_add", False),
                    can_edit=perm_data.get("can_edit", False),
                    can_delete=perm_data.get("can_delete", False),
                    can_export=perm_data.get("can_export", False),
                    can_print=perm_data.get("can_print", False),
                )
                db.session.add(rp)

        log_action(ACTION_UPDATE, "role", role.id,
                   old_values={"name": old_name},
                   new_values={"name": role.name})
        db.session.commit()
        return role

    @staticmethod
    def delete_role(role_id: int) -> Role:
        role = Role.query.get(role_id)
        if not role or role.is_deleted:
            raise NotFoundError("Role not found.")
        if role.is_system:
            raise ForbiddenError("Cannot delete a system role.")
        if role.users.filter_by(is_deleted=False).count() > 0:
            raise ConflictError("Cannot delete a role that has assigned users.")

        role.soft_delete()
        log_action(ACTION_SOFT_DELETE, "role", role.id)
        db.session.commit()
        return role

    # ── Menus ────────────────────────────────────────────────
    @staticmethod
    def create_menu(data: dict) -> Menu:
        menu = Menu(
            label=data["label"].strip(),
            icon=data.get("icon", "").strip() or None,
            url=data.get("url", "").strip() or None,
            parent_id=data.get("parent_id"),
            sort_order=data.get("sort_order", 0),
            is_active=data.get("is_active", True),
        )
        db.session.add(menu)
        log_action(ACTION_CREATE, "menu", None, new_values={"label": menu.label})
        db.session.commit()
        return menu

    @staticmethod
    def update_menu(menu_id: int, data: dict) -> Menu:
        menu = Menu.query.get(menu_id)
        if not menu:
            raise NotFoundError("Menu item not found.")

        allowed = {"label", "icon", "url", "parent_id", "sort_order", "is_active"}
        for key in allowed:
            if key in data:
                setattr(menu, key, data[key])

        log_action(ACTION_UPDATE, "menu", menu.id)
        db.session.commit()
        return menu

    @staticmethod
    def delete_menu(menu_id: int) -> Menu:
        menu = Menu.query.get(menu_id)
        if not menu:
            raise NotFoundError("Menu item not found.")
        # Check for children
        if menu.children.count() > 0:
            raise ConflictError("Cannot delete a menu item that has sub-items.")
        # Check for role permissions referencing this menu
        if RolePermission.query.filter_by(menu_id=menu.id).count() > 0:
            raise ConflictError("Cannot delete a menu item with assigned permissions.")

        db.session.delete(menu)
        log_action(ACTION_SOFT_DELETE, "menu", menu_id)
        db.session.commit()

    @staticmethod
    def get_menu_tree():
        """Build a nested menu tree for the sidebar."""
        menus = Menu.query.filter_by(is_active=True).order_by(
            Menu.parent_id, Menu.sort_order
        ).all()
        menu_map = {m.id: {
            "id": m.id, "label": m.label, "icon": m.icon,
            "url": m.url, "sort_order": m.sort_order,
            "parent_id": m.parent_id, "children": [],
        } for m in menus}

        roots = []
        for m in menus:
            node = menu_map[m.id]
            if m.parent_id and m.parent_id in menu_map:
                menu_map[m.parent_id]["children"].append(node)
            else:
                roots.append(node)
        return roots

    @staticmethod
    def get_user_menu_tree(user):
        """Build the sidebar tree filtered by user's role permissions."""
        perms = RolePermission.query.filter_by(
            role_id=user.role_id
        ).filter(RolePermission.can_view == True).all()  # noqa: E712
        allowed_menu_ids = {p.menu_id for p in perms}

        menus = Menu.query.filter_by(is_active=True).order_by(
            Menu.parent_id, Menu.sort_order
        ).all()

        # Include parents of allowed children
        menu_map = {}
        for m in menus:
            menu_map[m.id] = m

        visible_ids = set(allowed_menu_ids)
        for mid in allowed_menu_ids:
            m = menu_map.get(mid)
            while m and m.parent_id:
                visible_ids.add(m.parent_id)
                m = menu_map.get(m.parent_id)

        visible_menus = [m for m in menus if m.id in visible_ids]
        node_map = {m.id: {
            "id": m.id, "label": m.label, "icon": m.icon,
            "url": m.url, "children": [],
        } for m in visible_menus}

        roots = []
        for m in visible_menus:
            node = node_map[m.id]
            if m.parent_id and m.parent_id in node_map:
                node_map[m.parent_id]["children"].append(node)
            else:
                roots.append(node)
        return roots
