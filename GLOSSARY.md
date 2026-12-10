# Knowledge Library

The knowledge library of a single company. Employees publish documents into workspaces, and ask questions that are answered from the documents they are allowed to read.

## Language

**Organization**:
The one company this library serves. Every **Employee**, **Workspace**, and **Document** belongs to it.
_Avoid_: Tenant, customer, account

**Employee**:
A person who belongs to the **Organization**. Their account is created by an **Administrator**; they do not register themselves.
_Avoid_: User, member, staff

**Administrator**:
An **Employee** who can create **Employee** accounts.
_Avoid_: Admin, owner, superuser

**Workspace**:
A named partition of the **Organization**. An **Employee** is not in every **Workspace**, and can read or publish only in **Workspace**s they belong to.
_Avoid_: Department, team, folder, project, library

**Document**:
A piece of knowledge an **Employee** publishes into exactly one **Workspace**. It is either text that **Employee** wrote or a file that **Employee** uploaded, and every **Employee** in that **Workspace** can read it as soon as it is published.
_Avoid_: Article, PDF, file, literature, 文献, draft

**Conversation**:
A private session owned by one **Employee**. Its answers are drawn only from **Document**s in **Workspace**s that **Employee** belongs to, and each answer names those **Document**s.
_Avoid_: Search, chat
