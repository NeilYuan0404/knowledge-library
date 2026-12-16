# Knowledge Library

The knowledge library of a single company. Employees publish documents into workspaces, and ask questions that are answered from the documents they are allowed to read.

## Language

**Organization**:
The one company this library serves. Every **Employee**, **Workspace**, and **Document** belongs to it.
_Avoid_: Tenant, customer, account

**Employee**:
A person who belongs to the **Organization**, possibly to no **Workspace**. An **Administrator** adds the **Employee** to the library, may set their password, and may disable them so the person can no longer sign in. Disabling keeps the person's **Workspace** memberships and **Document**s; an **Administrator** can re-enable them later.
_Avoid_: User, member, staff

**Administrator**:
An **Employee** who manages accounts and **Workspace** membership, and who can read, change, or delete any **Document** without belonging to its **Workspace**. The first is created when the **Organization** is set up; others may be appointed or dismissed, but the last cannot be dismissed or disabled. An **Administrator** cannot dismiss or disable themself; another **Administrator** must do it.
_Avoid_: Admin, owner, superuser

**Workspace**:
A named partition of the **Organization**; no two share a name. Only an **Administrator** creates, renames, or deletes one, or changes which **Employee**s belong to it; ending that belonging leaves its **Document**s in place, and a **Workspace** that still contains a **Document** cannot be deleted.
_Avoid_: Department, team, folder, project, library

**Document**:
A piece of knowledge one **Employee** publishes into exactly one **Workspace** they belong to, and it stays there, under a title that **Employee** chooses and that need not be unique. It is either Markdown the **Employee** wrote directly in the library, edited in place, or a PDF or `.docx` file they uploaded, which is replaced rather than edited. It names that **Employee** and any **Administrator** who later changes it; that **Employee** can change or delete it only while they can still read it, and an **Administrator** always can.
_Avoid_: Article, PDF, file, literature, 文献, draft

**Conversation**:
A private session kept for one **Employee**; no other **Employee** can read it. Answers come only from **Document**s that **Employee** can currently read, each citing one specific **Document** by its title, and admit when none apply; earlier answers remain after a cited **Document** can no longer be opened.
_Avoid_: Search, chat
