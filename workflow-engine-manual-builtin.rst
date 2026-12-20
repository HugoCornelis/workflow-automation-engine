THE WORKFLOW ENGINE
###################





.. image:: /usr/local/neurospaces/images/logos/cables-bw-final-comp-1-shrunk-cropped-reduced-bottom-640x170.png
   :alt: vigilia-workflow-engine
   :scale: 50
   :align: center

This manual was automatically generated with the command line:

.. code-block:: bash

    /usr/local/bin/workflow builtin manual builtin

Draft Specification Manual: target ``builtin``
**********************************************




Target: builtin
===============



The builtin target starts new projects and upgrades existing ones.



A new workflow configuration is started with the command:

.. code-block:: bash
   :linenos:

workflow builtin project_start <project-name>

This configuration is then installed in your local workspace (such as
``~/.local/bin``), with the command:

.. code-block:: bash
   :linenos:

workflow builtin configuration_install -- --commands --git





Alphabetical list of ``builtin`` operations
===========================================



Operation: builtin ai_query
---------------------------

workflow builtin ai_query: Use OpenAI to explain this project.

synopsis:
~~~~~~~~~

.. code-block:: bash

builtin ai_query <pdf-file> <query-string>

arguments:
~~~~~~~~~~

    ``ARGV[0]``: The name of the PDF manual of this project.

    ``ARGV[1]``: The query string with your question.


Operation: builtin configuration_archive
----------------------------------------

workflow builtin configuration_archive: create a tarball with the configuration of the current workflow project.

synopsis:
~~~~~~~~~

.. code-block:: bash

builtin configuration_archive <tarball-name>

arguments:
~~~~~~~~~~

    ``ARGV[0]``: name of the tarball.  Recognized filename extensions are 'tar.gz', 'tar.bz2', '.tgz' and '.tbz'.



Operation: builtin configuration_directory_print
------------------------------------------------

workflow builtin configuration_directory_print : print the directory where the configuration of this project is found.

arguments:
~~~~~~~~~~

    none.


Operation: builtin configuration_fetch
--------------------------------------

workflow builtin configuration_fetch: do 'git fetch' in the workflow project directory to fetch the latest changes without updating the current workflow configuration.


Operation: builtin configuration_implementation_links_cleanup
------------------------------------------------------------

Preview or explicitly remove verified legacy implementation links for a
single project. Invoke the installed project launcher, or invoke ``workflow``
from its source configuration directory. Without options this is a preview;
``-- --apply`` removes verified links unless global ``--dry-run`` is active,
which prints literal shell-quoted unlink commands. Manual execution bypasses
the final ownership recheck.
Only registered, existing regular implementation files with a matching direct
symlink and a matching configuration locator in the user bin directory are
eligible. Source files, locators, launchers, ordinary files, foreign, dangling
and unregistered links are preserved. Do not run concurrently with project
installation or renaming.


Operation: builtin configuration_install
----------------------------------------

workflow builtin configuration_install : install or upgrade the workflow scripts that are found in the current directory.

options:
~~~~~~~~

    ``--bash-completion``: configure bash completion in .bashrc if they are not there yet.

    ``--commands``: install or upgrade the command configuration to ~/bin or ~/.local/bin.

    ``--implementation-links``: explicitly create legacy command implementation
    links with --commands. By default, or with --no-implementation-links, only
    the configuration locator is installed with --commands. Existing links
    are not removed.

    ``--engine``: create a symbolic link to the workflow engine in ~/bin or ~/.local/bin.

    ``--force``: don't use this.

    ``--git``: create a git repository for the workflow configuration.

    ``--path-in-bashrc``: update .bashrc to include ~/bin or ~/.local/bin in PATH.

    ``--report``: report on what is being done.


Colour configuration files remain in the project directory. The old
``--aliasses`` and ``--grc-configuration`` flags are accepted as no-ops.



Operation: builtin configuration_pull
-------------------------------------

workflow builtin configuration_pull: do 'git pull' in the workflow project directory to fetch the latest changes and immediately update the current workflow configuration.


Operation: builtin docker_containers_start
------------------------------------------

workflow builtin docker_containers_start: Start the docker images / containers that are required for the roles in this project.

synopsis:
~~~~~~~~~

.. code-block:: bash

builtin docker_containers_start <docker-role-name> [ -- <options> ]

arguments:
~~~~~~~~~~

    ``ARGV[0]``: The name of a Docker role.

options:
~~~~~~~~

    ``--restart``: Stop, then start the Docker container.

    ``--no-restart``: Do not start the Docker container, this is the default.


Operation: builtin docker_exec
------------------------------

workflow builtin docker_exec: Start the docker images / containers that are required for the roles in this project.

synopsis:
~~~~~~~~~

.. code-block:: bash

builtin docker_exec <docker-role-name> '<command-to-run-inside-the-container>'

arguments:
~~~~~~~~~~

    ``ARGV[0]``: The name of a Docker role.

    ``ARGV[1]``: A command to run inside the container, likely quoted.



Operation: builtin docker_images_build
--------------------------------------

workflow builtin docker_images_build: Build the docker images that are required for the roles in this project.

arguments:
~~~~~~~~~~

    ``ARGV[0]``: The name of a Docker role.



Operation: builtin grep_code
----------------------------

workflow builtin grep_code: Grep for a regex in the workflow code scripts of the selected workflow projects.

synopsis:
~~~~~~~~~

.. code-block:: bash

builtin grep_code <grep-regex> [ <project-name-regex> <project-name-regex> ... ]

arguments:
~~~~~~~~~~

    ``ARGV[0]``: A regular expression to search for.

    ``ARGV[1] and following``: Regular expressions to match with project names.  The default is this project if there is one, else all known projects.



Operation: builtin grep_commands
--------------------------------

workflow builtin grep_commands: Grep for a regex in the workflow commands of the selected workflow projects.

synopsis:
~~~~~~~~~

.. code-block:: bash

builtin grep_commands <grep-regex> [ <project-name-regex> <project-name-regex> ... ]

arguments:
~~~~~~~~~~

    ``ARGV[0]``: A regular expression to match the target against, ':all' for all targets.

    ``ARGV[1]``: A regular expression to match the commands against, ':all' for all commands.

    ``ARGV[2] and following``: Regular expressions to match with project names.  The default is this project if there is one, else all known projects.



Operation: builtin lint
-----------------------

workflow builtin lint: Generate a report about missing functions for one or more targets.

synopsis:
~~~~~~~~~

.. code-block:: bash

builtin lint [ <target-regex> ... ] [ -- <--options> ]

arguments:
~~~~~~~~~~

    ``ARGV[0]``: One or more regular expressions to match the target against, ':all' for all targets.

options:
~~~~~~~~

    ``--bash-completors``: Check if the bash completion functions are implemented.

    ``--help-pagers``: Check if the help pages are implemented.


Operation: builtin manual
-------------------------

workflow builtin manual : generate the manual, optionally of a target given on the command line.

synopsis:
~~~~~~~~~

.. code-block:: bash

builtin manual [ <target> ] [ -- <--options> ]

arguments:
~~~~~~~~~~

    ``ARGV[0]``: The regular expression target to which to build a manual.
             Without a project the default is 'builtin'.
             With a project the default is everything except 'builtin'.

    ``ARGV[1]``: The type of manual (now always specification, later maybe also user).

options:
~~~~~~~~

    ``--input-md``: Assume an input format of MarkDown.

    ``--input-rst``: Assume an input format of ReStructuredText, this is the default.

    ``--output-pdf``: Generate a PDF document.

    ``--remove-intermediate-files``: Remove intermediate files.

    ``--view``: Start the ``okular`` viewer on the generated ``pdf`` document.


Operation: builtin project_rename
---------------------------------

workflow builtin project_rename: Rename the project from which this command is invoked (the 'current' project).

synopsis:
~~~~~~~~~

.. code-block:: bash

builtin project_rename <new-project-name> [ <'also-bashrc'> ]

arguments:
~~~~~~~~~~

    ``ARGV[0]``: the new project name.

    ``ARGV[1]``: the string 'also-bashrc' if you want your ~/.bashrc to be updated automatically.

Note that carelessly updating your ``~/.bashrc`` is risky.



Operation: builtin project_start
--------------------------------

workflow builtin project_start: start a new project with a given name in the current directory.

This will create a project descriptor, a configuration file and an
empty command file in the current working directory.

arguments:
~~~~~~~~~~

    ``ARGV[0]``: name of the new project.


Operation: builtin role_add
---------------------------

workflow builtin role_add: add a new role and update the configuration to integrate it.

synopsis:
~~~~~~~~~

.. code-block:: bash

builtin role_add <role-name> <role-description> [-- <options>]

arguments:
~~~~~~~~~~

    ``ARGV[0]``: name of the new role.

    ``ARGV[1]``: description of the new role.

options:
~~~~~~~~

    ``--dockerfile``: A reference to a docker file.  This also configures the new role as a docker role.

    ``--localuser``: Set this for a local user role.

    ``--scp-options``: Something like ' -o LogLevel=ERROR -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null'.

    ``--ssh-options``: Something like ' -o LogLevel=ERROR -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null'.

    ``--ssh-password``: Be careful not to expose passwords that are sensitive (read them through a separate piece of code and insert them in the configuration afterwards).

    ``--ssh-port``: This defaults to 22.

    ``--ssh-server``: An IP address or known host name.

    ``--ssh-user``: The ssh user name.

    ``--tmux-session``: The tmux session name.

notes:
~~~~~~

It is possible to combine options but you may have to tweak the remote policy after adding the role.  For example, this is a valid configuration:

.. code-block:: bash

  tmux_ssh_cd:
    description: interaction with the combined ssh / tmux session to test cd commands
    name: tmux_ssh_cd
    remote_policy: 'tmux send-keys -t ssh_cd '
    ssh_options: -o LogLevel=ERROR -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null
    ssh_password: harness
    ssh_port: 22
    ssh_server: 172.18.0.22
    ssh_user: root



Operation: builtin role_print
-----------------------------

workflow builtin role_print: Print the known roles.

arguments:
~~~~~~~~~~

    ``ARGV[0]``: a regex to match with the roles in the output, default is '``.*``',
                 '``^docker_``' prints Docker roles,
                 '``^serial_``' prints serial console roles,
                 '``^tmux_``' prints tmux roles.


Operation: builtin target_add
-----------------------------

workflow builtin target_add: add a new target and update the configuration to integrate it.

synopsis:
~~~~~~~~~

.. code-block:: bash

builtin target_add <target-name> <target-description> [-- <options>]

arguments:
~~~~~~~~~~

    ``ARGV[0]``: name of the new target.

    ``ARGV[1]``: description of the new target.

options:
~~~~~~~~

    ``--install-commands-pl``: install a perl command file template.

    ``--install-commands-py``: install a python command file template.

    ``--install-commands-sh``: install a shell command file template.


Operation: builtin tmux_sessions_create
---------------------------------------

workflow builtin tmux_sessions_create: Create one or more configured tmux session(s).

    ARGV[0]: Optional name of a configured tmux session (the default is all configured sessions).

Configured tmux sessions are:
    


Operation: builtin tmux_sessions_kill
-------------------------------------

workflow builtin tmux_sessions_kill: Kill one or more configured tmux session(s).

    ARGV[0]: Optional name of a configured tmux session (the default is all configured sessions).

Configured tmux sessions are:
    


Operation: builtin workflow_add
-------------------------------

workflow builtin workflow_add: Add a new workflow.

synopsis:
~~~~~~~~~

.. code-block:: bash

builtin workflow_add <target-name> <operation-name> [ -- <options> ]

arguments:
~~~~~~~~~~

    ``ARGV[0]``: The target to which the workflow will be added.

    ``ARGV[1]``: The name of the operation, internally this name will be prefixed with the target name.


options:
~~~~~~~~

    ``--add-templates``: Add templates and explanatory comments to the created implementation ('all', or 'options', 'completions', 'help', or a combination of those).

    ``--bash-history``: A list of comma seperated items in the bash history that are added to the workflow.

    ``--editor``: Invoke the editor in $WORKFLOW_EDITOR to inspect and edit the workflow after it has been created.

    ``--filename``: Use this file to add the new workflow to, this file must already exist in the configuration.

    ``--pl``: Create the workflow in a Perl workflow file, the filename is derived from the target and operation names.

    ``--py``: Create the workflow in a Python workflow file, the filename is derived from the target and operation names, this is the default.



Operation: builtin workflow_file_remove
---------------------------------------

workflow builtin workflow_file_remove: Remove a file that implements workflows.

synopsis:
~~~~~~~~~

.. code-block:: bash

builtin workflow_file_remove <workflow-filename>

arguments:
~~~~~~~~~~

    ``ARGV[0]``: The workflow filename (tab completion is available).


Operation: builtin workflow_file_rename
---------------------------------------

workflow builtin workflow_file_rename: Rename a file that implements workflows.

synopsis:
~~~~~~~~~

.. code-block:: bash

builtin workflow_file_rename <old-filename> <new-filename>

arguments:
~~~~~~~~~~

    ``ARGV[0]``: The old filename (tab completion is available).

    ``ARGV[1]``: The new filename.


Operation: builtin workflow_filenames_known
-------------------------------------------

workflow builtin workflow_filenames_known : print the known command filenames to stdout.

synopsis:
~~~~~~~~~

.. code-block:: bash

builtin workflow_filenames_known [ <full-or-relative-paths> ]

arguments:
~~~~~~~~~~

    ``ARGV[0]``: '``full-paths``' or '``relative-paths``'.



Operation: builtin workflow_locate
----------------------------------

workflow builtin workflow_locate: Report where a Perl workflow function is implemented.

synopsis:
~~~~~~~~~

.. code-block:: bash

builtin workflow_locate <target> <operation>
builtin workflow_locate <target>_<operation>
builtin workflow_locate Command::<target>_<operation>

examples:
~~~~~~~~~

.. code-block:: bash

workflow builtin workflow_report builtin lint
workflow builtin workflow_report builtin_lint
workflow builtin workflow_report Command::builtin_lint

arguments:
~~~~~~~~~~

    ``ARGV[0]`` and optionally ``ARGV[1]``: The workflow function to inspect.

notes:
~~~~~~

    The report is most precise for Perl subs compiled after the program starts.
    Shell and YAML workflows are not Perl subroutines.  Python/Inline workflows
    may report the generated Perl wrapper rather than the original Python line.

