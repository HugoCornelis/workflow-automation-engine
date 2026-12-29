``workflow`` builtin command reference
======================================

Source-derived portable help snapshot
-------------------------------------

This reference includes all explicitly named builtin help handlers from
the trusted source tree. It is not a generated project manual: no
project configuration was loaded and no operation was executed.
The installed engine and its live ``--help`` output are authoritative.
Configured tmux session names are placeholders. Package help is listed
separately; imported operation names depend on project configuration.
The Buildroot package-list/dependency implementations are incomplete.

Content SHA-256::

    2a95537e42304c1939e5e49db206b171db7e0969fd26cad5d943ee9bcb66f19e

Getting started
---------------

Create a project in an empty directory and install its launcher::

    workflow builtin project_start my-project
    workflow builtin configuration_install -- --commands --no-bash-completion
    export PATH="$HOME/.local/bin:$HOME/bin:$PATH"
    my-project-workflow --help-workflows

For the native live manual, use ``workflow builtin manual builtin``;
for project documentation, use ``my-project-workflow builtin manual``.
Inspect the current command help before running a destructive operation.
AI queries may upload documents; review sensitive content first.

Core builtin operations
-----------------------

Operation: ai_document_query
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin ai_document_query: Use OpenAI to explain this project.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin ai_document_query [options] <pdf-file> <query-string>

    options:
    ~~~~~~~~

        ``--api-key <key>``: use this OpenAI API key for the request.  If this
        option is omitted, the OpenAI client uses the configured token from
        volatile storage or the ``OPENAI_API_KEY`` environment variable.

        ``--base-url <url>``: use this OpenAI-compatible API base URL.  The
        default is ``https://api.openai.com/v1``.

        ``--model <model>``: use this model for the document query.  The default
        is the model configured by the OpenAI client.

        ``--purpose <purpose>``: use this purpose when uploading the PDF file.
        The default is ``user_data``.

        ``--stream-live``: print streamed answer tokens live on STDERR while
        keeping the final YAML result on STDOUT.

        ``--no-stream-live``: disable live token printing.  This is the default.

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: The name of the PDF manual of this project.

        ``ARGV[1]``: The query string with your question.

Operation: ai_query
~~~~~~~~~~~~~~~~~~~

::

    workflow builtin ai_query: Generate this project's manual and use OpenAI to query
        them.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin ai_query [options] <query-string>

    options:
    ~~~~~~~~

        ``--api-key <key>``: use this OpenAI API key for the request.  If this
        option is omitted, the OpenAI client uses the configured token from
        volatile storage or the ``OPENAI_API_KEY`` environment variable.

        ``--base-url <url>``: use this OpenAI-compatible API base URL.  The
        default is ``https://api.openai.com/v1``.

        ``--model <model>``: use this model for the document query.  The default
        is the model configured by the OpenAI client.

        ``--purpose <purpose>``: use this purpose when uploading the PDF file.
        The default is ``user_data``.

        ``--stream-live``: print streamed answer tokens live on STDERR while keeping the
            final YAML result on STDOUT, this is the default.

        ``--no-stream-live``: disable live token printing.

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: The query string with your question.

Operation: ai_set_api_token
~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin ai_set_api_token: Store an OpenAI API token in this project's
        volatile storage.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin ai_set_api_token [<token-file>]

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: optional file containing the OpenAI API token.  Leading and
        trailing whitespace is removed.  When no filename is given, the token is
        read from the ``OPENAI_API_KEY`` environment variable.

    The token is stored as ``secret-tokens/openai.yml`` in the project's volatile
    storage, where the existing OpenAI client retrieves it.  The command does not
    print the token and restricts access to the token directory and file.

Operation: colour_configuration_validate
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin colour_configuration_validate: validate the project-local colour
        rules (optional argument: workflow or configuration).

Operation: configuration_archive
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin configuration_archive: create a tarball with the configuration of
        the current workflow project.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin configuration_archive <tarball-name>

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: name of the tarball.  Recognized filename extensions are 'tar.gz',
            'tar.bz2', '.tgz' and '.tbz'.

Operation: configuration_browse
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin configuration_browse: browse the selected project's configuration
        (pass browser arguments after --).

Operation: configuration_directory_print
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin configuration_directory_print : print the directory where the
        configuration of this project is found.

    arguments:
    ~~~~~~~~~~

        none.

Operation: configuration_fetch
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin configuration_fetch: do 'git fetch' in the workflow project
        directory to fetch the latest changes without updating the current workflow
        configuration.

Operation: configuration_implementation_links_cleanup
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin configuration_implementation_links_cleanup: preview or explicitly
        remove verified legacy implementation links.

        Invoke for one installed project, or from its source configuration directory.
        Without options, only list removal candidates. Use -- --apply to remove them;
        the global --dry-run option prints literal shell commands without removing.
        Manually executing those commands bypasses the builtin ownership recheck.

        Only registered, existing regular implementation files with matching direct
        symbolic links and a matching configuration locator in ~/bin or ~/.local/bin
        are eligible. Source files, launchers, locators, ordinary files, foreign,
        dangling and unregistered links are not removed. Redirected bin directories
        are not traversed. This is local maintenance; do not run it concurrently
        with configuration installation, rename or other directory modifications.

Operation: configuration_install
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin configuration_install : install or upgrade the workflow scripts
        that are found in the current directory.

    options:
    ~~~~~~~~

        ``--bash-completion``: configure bash completion in .bashrc if they are not
            there yet.

        ``--commands``: install or upgrade the command configuration to ~/bin or
            ~/.local/bin.

        ``--implementation-links``: explicitly create legacy command implementation
        links with --commands (for older consumers). By default, or with
        --no-implementation-links, only the configuration locator is installed with
        --commands. Existing implementation links are not removed.

        ``--engine``: create a symbolic link to the workflow engine in ~/bin or
            ~/.local/bin.

        ``--engine-path PATH``: select an executable engine for the project launcher
        (absolute path, or relative to the current directory). The default remains
        /usr/local/bin/workflow; an explicit selection replaces an existing launcher
        symlink but never a regular file or directory. Incompatible with --no-engine.

        ``--force``: don't use this.

        ``--git``: create a git repository for the workflow configuration.

        ``--path-in-bashrc``: update .bashrc to include ~/bin or ~/.local/bin in PATH.

        ``--report``: report on what is being done.


    Colour configuration files remain in the project directory. The old
    --aliasses and --grc-configuration installation flags are accepted as no-ops.

Operation: configuration_pull
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin configuration_pull: do 'git pull' in the workflow project directory
        to fetch the latest changes and immediately update the current workflow
        configuration.

Operation: docker_containers_start
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin docker_containers_start: Start the docker images / containers that
        are required for the roles in this project.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin docker_containers_start <docker-role-name> [ -- <options> ]

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: The name of a Docker role.

    options:
    ~~~~~~~~

        ``--restart``: Stop, then start the Docker container.

        ``--no-restart``: Do not start the Docker container, this is the default.

Operation: docker_exec
~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin docker_exec: Start the docker images / containers that are required
        for the roles in this project.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin docker_exec <docker-role-name>
        '<command-to-run-inside-the-container>'

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: The name of a Docker role.

        ``ARGV[1]``: A command to run inside the container, likely quoted.

Operation: docker_images_build
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin docker_images_build: Build the docker images that are required for
        the roles in this project.

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: The name of a Docker role.

Operation: grep_code
~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin grep_code: Grep for a regex in the workflow code scripts of the
        selected workflow projects.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin grep_code <grep-regex> [ <project-name-regex> <project-name-regex>
        ... ]

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: A regular expression to search for.

        ``ARGV[1] and following``: Regular expressions to match with project names.  The
            default is this project if there is one, else all known projects.

Operation: grep_commands
~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin grep_commands: Grep for a regex in the workflow commands of the
        selected workflow projects.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin grep_commands <target-regex> <commands-regex> [
        <project-name-regex> <project-name-regex> ... ]

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: A regular expression to match the target against, ':all' for all
            targets.

        ``ARGV[1]``: A regular expression to match the commands against, ':all' for all
            commands.

        ``ARGV[2] and following``: Regular expressions to match with project names.  The
            default is this project if there is one, else all known projects.

Operation: lint
~~~~~~~~~~~~~~~

::

    workflow builtin lint: Generate a report about missing functions for one or more
        targets.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin lint [ <target-regex> ... ] [ -- <--options> ]

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: One or more regular expressions to match the target against, ':all'
            for all targets.

    options:
    ~~~~~~~~

        ``--bash-completors``: Check if the bash completion functions are implemented.

        ``--help-pagers``: Check if the help pages are implemented.

Operation: manual
~~~~~~~~~~~~~~~~~

::

    workflow builtin manual : generate the manual, optionally of a target given on the
        command line.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin manual [ <target> ] [ -- <--options> ]

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: The regular expression target to which to build a manual.
                Without a project the default is 'builtin'.
                With a project the default is everything except 'builtin'.

        ``ARGV[1]``: The type of manual (now always specification, later maybe also
            user).

    options:
    ~~~~~~~~

        ``--input-md``: Assume an input format of MarkDown.

        ``--input-rst``: Assume an input format of ReStructuredText, this is the
            default.

        ``--include-interactions``: Include the interaction diagram of each documented
            operation, this is the default.

        ``--no-include-interactions``: Do not include interaction diagrams in the
            generated manual.

        ``--output-pdf``: Generate a PDF document.

        ``--remove-intermediate-files``: Remove intermediate files.

        ``--view``: Start the ``okular`` viewer on the generated ``pdf`` document.

Operation: project_rename
~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin project_rename: Rename the project from which this command is
        invoked (the 'current' project).

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin project_rename <new-project-name> [ <'also-bashrc'> ]

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: the new project name.

        ``ARGV[1]``: the string 'also-bashrc' if you want your ~/.bashrc to be updated
            automatically.

    Note that carelessly updating your ``~/.bashrc`` is risky.

Operation: project_start
~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin project_start: start a new project with a given name in the current
        directory.

    This will create a project descriptor, a configuration file and an
    empty command file in the current working directory.

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: name of the new project.

    options:
    ~~~~~~~~

        ``--minimal``: create only the project descriptor and configuration, without
            example command files.

        ``--perl``: create the Perl example command file.

        ``--python``: create the Python example command file.

        ``--shell``: create the shell example command file.

    When none of ``--minimal``, ``--perl``, ``--python`` or ``--shell`` is given, all
        example command files are created.

Operation: role_add
~~~~~~~~~~~~~~~~~~~

::

    workflow builtin role_add: add a new role and update the configuration to integrate
        it.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin role_add <role-name> <role-description> [-- <options>]

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: name of the new role.

        ``ARGV[1]``: description of the new role.

    options:
    ~~~~~~~~

        ``--dockerfile``: A reference to a docker file.  This also configures the new
            role as a docker role.

        ``--localuser``: Set this for a local user role.

        ``--scp-options``: Something like ' -o LogLevel=ERROR -o
            StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null'.

        ``--ssh-options``: Something like ' -o LogLevel=ERROR -o
            StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null'.

        ``--ssh-password``: Be careful not to expose passwords that are sensitive (read
            them through a separate piece of code and insert them in the configuration
            afterwards).

        ``--ssh-port``: This defaults to 22.

        ``--ssh-server``: An IP address or known host name.

        ``--ssh-user``: The ssh user name.

        ``--tmux-session``: The tmux session name.

    notes:
    ~~~~~~

    It is possible to combine options but you may have to tweak the remote policy after
        adding the role.  For example, this is a valid configuration:

    .. code-block:: bash

      tmux_ssh_cd:
        description: interaction with the combined ssh / tmux session to test cd
            commands
        name: tmux_ssh_cd
        remote_policy: 'tmux send-keys -t ssh_cd '
        ssh_options: -o LogLevel=ERROR -o StrictHostKeyChecking=no -o
            UserKnownHostsFile=/dev/null
        ssh_password: harness
        ssh_port: 22
        ssh_server: 172.18.0.22
        ssh_user: root

Operation: role_print
~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin role_print: Print the known roles.

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: a regex to match with the roles in the output, default is '``.*``',
                '``^docker_``' prints Docker roles,
                '``^serial_``' prints serial console roles,
                '``^tmux_``' prints tmux roles.

Operation: target_add
~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin target_add: add a new target and update the configuration to
        integrate it.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin target_add <target-name> <target-description> [-- <options>]

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: name of the new target.

        ``ARGV[1]``: description of the new target.

    options:
    ~~~~~~~~

        ``--install-commands-pl``: install a perl command file template.

        ``--install-commands-py``: install a python command file template.

        ``--install-commands-sh``: install a shell command file template.

Operation: tmux_sessions_create
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin tmux_sessions_create: Create one or more configured tmux
        session(s).

        ARGV[0]: Optional name of a configured tmux session (the default is all
            configured sessions).

    Configured tmux sessions are:
        <project-specific>

Operation: tmux_sessions_kill
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin tmux_sessions_kill: Kill one or more configured tmux session(s).

        ARGV[0]: Optional name of a configured tmux session (the default is all
            configured sessions).

    Configured tmux sessions are:
        <project-specific>

Operation: workflow_add
~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin workflow_add: Add a new workflow.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin workflow_add <target-name> <operation-name> [ -- <options> ]

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: The target to which the workflow will be added.

        ``ARGV[1]``: The name of the operation, internally this name will be prefixed
            with the target name.


    options:
    ~~~~~~~~

        ``--template``: Select a template from workflow_templates.

        ``--parameter``: Declare NAME:integer|string:DEFAULT for the Python
            parameterized template; use shell variables in commands.

        ``--from-document`` and ``--workflow-id``: Import one marked document workflow
            without executing it.

        ``--add-templates``: Add templates and explanatory comments to the created
            implementation ('all', or 'options', 'completions', 'help', or a combination
            of those).

        ``--bash-history``: A list of comma-separated physical lines or ranges in the
            Bash history that are added to the workflow.

        ``--editor``: Invoke the editor in $WORKFLOW_EDITOR to inspect and edit the
            workflow after it has been created.

        ``--filename``: Use this file to add the new workflow to, this file must already
            exist in the configuration.

        ``--pl``: Create the workflow in a Perl workflow file, the filename is derived
            from the target and operation names.

        ``--py``: Create the workflow in a Python workflow file, the filename is derived
            from the target and operation names, this is the default.

        ``--command``: Append a shell command; repeat to preserve order.

        ``--from-file`` / ``--from-stdin``: Import one complete Bash procedure.

        ``--sh``: Preserve the procedure as a native shell file in an existing target
            shell directory.

        ``--description``: Set generated operation help.

        ``--role``: Schedule native Python/Perl commands on a configured role.

        ``--preview``: Print a JSON source-change plan without writing files or opening
            the editor.

        ``--output-json``: Print the applied source-change plan as JSON.

Operation: workflow_author
~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin workflow_author: Interactively propose a workflow; use --apply to
        write source.

Operation: workflow_edit
~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin workflow_edit: Edit a source-relative Python, Perl or shell file
        and validate it.
    Uses WORKFLOW_EDITOR, VISUAL, EDITOR or vi. Edits are not automatically reverted.

Operation: workflow_file_remove
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin workflow_file_remove: Remove a file that implements workflows.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin workflow_file_remove <workflow-filename>

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: The workflow filename (tab completion is available).

Operation: workflow_file_rename
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin workflow_file_rename: Rename a file that implements workflows.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin workflow_file_rename <old-filename> <new-filename>

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: The old filename (tab completion is available).

        ``ARGV[1]``: The new filename.

Operation: workflow_filenames_known
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin workflow_filenames_known : print the known command filenames to
        stdout.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin workflow_filenames_known [ <full-or-relative-paths> ]

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: '``full-paths``' or '``relative-paths``'.

Operation: workflow_generate
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin workflow_generate: Propose a workflow using AI (never writes or
        executes).

    workflow builtin workflow_generate TARGET OPERATION -- --prompt TEXT [--context FILE
        ...] [--model MODEL] [--role ROLE]

    Selected files and target/role names are sent to the configured OpenAI service. Do
        not include secrets.

Operation: workflow_import
~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin workflow_import: import a builtin workflow package so that its
        workflows become available under a short, project local target alias.

    This enables, through the project file
        '<name>-configuration-data/workflow_imports.yml', the workflows of a builtin
        package (as listed by '--help-builtin-packages-all') under a target alias of
        your choice.  For example, after

    .. code-block:: bash

    workflow builtin workflow_import git Command::Git

    the verbose invocation

    .. code-block:: bash

    workflow builtin Command::Git builtin_git_move_files_across_keep_history

    also becomes available as

    .. code-block:: bash

    workflow git move_files_across_keep_history

    The operations are auto derived from the builtin_* subs of the package, stripping
        the 'builtin_' prefix and an optional '<alias>_' prefix.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin workflow_import <target-alias> <builtin-package> [-- <options>]

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: the target alias under which to make the workflows available.

        ``ARGV[1]``: the builtin package to import, for example 'Command::Git'.

    options:
    ~~~~~~~~

        ``--description <text>``: the description shown for the imported target.

        ``--remove``: remove the named workflow import instead of adding it.

Operation: workflow_locate
~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin workflow_locate: Report where a Perl workflow function is
        implemented.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    workflow builtin workflow_locate <target> <operation>
    workflow builtin workflow_locate <target>_<operation>
    workflow builtin workflow_locate Command::<target>_<operation>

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

Operation: workflow_templates
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin workflow_templates: List offline workflow authoring templates.

Operation: workflow_validate
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    workflow builtin workflow_validate: Validate registered workflow sources and
        discover missing help/completion handlers.

        ``ARGV``: Optional source-relative .py, .pl or .sh filenames.

        ``--trusted-perl``: Run Perl compile checks (may execute compile-time code).

        ``--output-json``: Print structured diagnostics (default).

        A configured project is loaded normally; this is not a sandbox.
        Python and Bash syntax checks do not execute the generated procedure.

Package: Command::Buildroot
---------------------------

Operation: package_dependencies
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    <project>-workflow <imported-target> package_dependencies: List the dependencies of
        a given package.

Operation: packages
~~~~~~~~~~~~~~~~~~~

::

    <project>-workflow <imported-target> packages: List all the packages that Buildroot
        can build in a given configuration.

    This skips host-* (uninteresting) and target-* (buildroot special) packages.

Package: Command::Git
---------------------

Operation: git_move_files_across_keep_history
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    <project>-workflow <imported-target> git_move_files_across_keep_history: given a
        source and target git repository and a file in the
    source, copy the file with its Git history to the target repository.

    This workflow:

    (1) clones the two given repositories in the working_directory

    (2) in the cloned source repository, removes all files in the source
    branch, except the given file,

    (3) adds the cloned source repository as a remote to the cloned target
    repository

    (4) merges the source branch with the target branch.

    This workflow depends on 'git-filter-repo'.  To install it on Ubuntu
    you use:

    'sudo apt install git-filter-repo'

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: source_repo

        ``ARGV[1]``: source_branch with the file

        ``ARGV[2]``: target_repo

        ``ARGV[3]``: target working branch

        ``ARGV[4]``: working_directory, when '0' or an empty string,
            /tmp/working-directory is used

        ``ARGV[5] ... ``: filenames

    After the command has completed, you likely want to do:

    $ git pull <your-remote> $git_source_branch

    where <your-remote> repository is your base repository which may be
    the same as your source repository.

Operation: git_remove_all_history
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    <project>-workflow <imported-target> git_remove_all_history: in a working directory
        with a git repository, create a new git repository with the same content but
        without any history.

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: A directory name to hold the new repository, this will also be used
            for the intermediate tarball, it is useful to prefix it with '``../``'.

        ``ARGV[1]``: The commit message to use when adding the files to the new
            repository.

        ``ARGV[2]``: Optional, the URL of a repository where to push, if this is not
            given, no push is performed.

Package: Command::Qemu
----------------------

Operation: qemu_qcow2_mount
~~~~~~~~~~~~~~~~~~~~~~~~~~~

::

    <project>-workflow <imported-target> qemu_qcow2_mount: Mount a qcow2 image.

    synopsis:
    ~~~~~~~~~

    .. code-block:: bash

    <project>-workflow <imported-target> qemu_qcow2_mount <file-name> [
        <number-of-partitions> ]

    arguments:
    ~~~~~~~~~~

        ``ARGV[0]``: The filename of a qcow2 image.

        ``ARGV[1]``: An optional number of partitions inside the qcow2 image to mount.

