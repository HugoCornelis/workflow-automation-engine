##
## The neurospaces project : modeling tools for computational
## neuroscience.
##

##############################################################################
##'
##' The neurospaces project
##'
##' Copyright (C) 2007-2027 Hugo Cornelis
##'
##' Hugo Cornelis, hugo.cornelis@gmail.com
##'
##############################################################################


SUBDIRS = perl

HTML_UPLOAD_DIR = html/htdocs/neurospaces_project/$(PACKAGE)
HTML_SOURCE_DIR = vigilia/html

dist_bin_SCRIPTS = \
	bin/vigilia \
	bin/vigilia-modules \
	bin/vigilia-validate-junit \
	bin/vigilia-validate-run-metadata \
	bin/vigilia-validate-processing \
	bin/vigilia-publish-processing \
	bin/vigilia-validate-publication \
	bin/vigilia-evidence \
	bin/vigilia-process \
	bin/vigilia-sweep \
	bin/vigilia-execute \
	bin/vigilia-collection \
	bin/workflow \
	bin/cpu_trace_2_timeline \
	bin/cpu_timeline_compare \
	bin/ftrace_2_annotated \
	bin/cpu_timeline_2_figure

# Bootstrap-compatible local stage execution API for shell workflow plugins.
workflowruntimedir = $(datadir)/workflow-automation
dist_workflowruntime_DATA = bin/workflow-files/local-stage-execution.bash configured-workflows/document-workflows.py

workflowautomationtestdir=$(prefix)/neurospaces/workflow-automation
nobase_dist_workflowautomationtest_DATA=@TEST_SPECIFICATION_FILES@

workflowautomationimagesdir=$(prefix)/neurospaces/images
nobase_dist_workflowautomationimages_DATA = images/ns-main-logo-dark2.jpg logos/cables-bw-final-comp-1-shrunk-cropped-reduced-bottom-640x170.png

if INSTALL_BASH_COMPLETION
dist_bashcomp_DATA = bin/workflow-files/workflow.bash
endif

# the tests are copied overhere.
#
# The variable EXTRA_DIST could also be used here.

# Project-local colour files are distributed as templates, not installed into
# system colour directories. The native workflow engine reads project copies.
EXTRA_DIST = \
	ci/tests/test-workflow-export-sh.py \
	ci/tests/test-workflow-export-transports.py \
	ci/workflow-export-artifacts.py \
	ci/tests/test-workflow-export-artifacts.py \
	docs/design/workflow-shell-export.md \
	docs/tutorials/spring-mass-export.md \
	examples/spring-mass-export \
	ci/preliminary-specifications/workflow-export-sh-regression.module.yml \
	ci/tests/test-knowledge-authoring.py \
	docs/reference/vigilia-authoring.schema.json \
	ci/preliminary-specifications/knowledge-authoring-regression.module.yml \
	.gitattributes \
	vigilia.config \
	bin/workflow-files/conf.neurospaces-configuration \
	bin/workflow-files/conf.neurospaces-workflow \
	bin/workflow-files/conf.workflow \
	configured-workflows/conf.automation-configuration \
	configured-workflows/conf.automation-workflow \
	bin/workflow-files/neurospaces-configuration \
	cpan \
	vigilia \
	license.txt \
	CONVERSIONS.md \
	docs/cpu_trace_2_timeline.md \
	docs/vigilia-processing-pipelines.md \
	docs/vigilia-processing-utilities.md \
	docs/vigilia-processing-publication.md \
	docs/vigilia-junit.md \
	docs/vigilia-report-tools.md \
	docs/vigilia-run-metadata.md \
	docs/vigilia-evidence-integrity.md \
	docs/vigilia-docker-preparation.md \
	docs/workflow-native-colour.md \
	ci/tests/test-workflow-native-colour.py \
	.github/workflows/regression-tests.yml \
	.gitlab-ci.yml \
	CONTRIBUTING.md \
	INSTALL \
	SECURITY.md \
	ci/ARTIFACTS.md \
	ci/CI-EVIDENCE.md \
	ci/EXECUTION.md \
	ci/README.md \
	ci/check-documentation.py \
	ci/documentation-manual.py \
	ci/download-artifacts.py \
	ci/execution_metadata.py \
	ci/install-dependencies.sh \
	ci/test.sh \
	ci/tests/test-documentation.py \
	ci/tests/test-markdown-view.py \
	ci/validate-report.pl \
	configure.ac \
	docs/README.md \
	docs/applications.md \
	docs/executable-knowledge-lifecycle.md \
	docs/ci-cd-architecture.md \
	docs/ci-docker-pilot.md \
	docs/ci-engine-integration-audit.md \
	docs/ci-test-profile-inventory.md \
	docs/design/documentation-audit-6474dc1.md \
	docs/installation.md \
	docs/reference/vigilia-configuration.md \
	docs/reference/vigilia-specifications.md \
	docs/reference/workflow-configuration.md \
	docs/reference/workflow-programming.md \
	docs/tag-query.md \
	docs/test-specification-prerequisites.md \
	docs/user-guide/vigilia.md \
	docs/user-guide/knowledge-authoring.md \
	docs/user-guide/workflow.md \
	docs/vigilia-assurance-policy.md \
	docs/vigilia-exit-code-exact-output-design.md \
	docs/vigilia-report-counters.md \
	docs/vigilia-requirements-trace.md \
	docs/vigilia-test-module-file-formats.md \
	docs/workflow-ai-queries-and-builtins.md \
	docs/workflow-python-inline-cache.md \
	docs/workflow-vigilia-ci-implementation-plan.docx \
	docs/workflow-vigilia-ci-implementation-plan.md \
	license-exceptions.txt \
	perl/Neurospaces/Tester.pm \
	run_harness.sh \
	workflow-engine-manual-builtin.pdf \
	workflow-engine-manual-builtin.rst \
	docs/design/README.md \
	docs/design/documentation-roadmap.md \
	docs/design/documentation-release-checklist.md \
	docs/engineering/README.md \
	docs/reference/README.md \
	docs/reference/knowledge-authoring.md \
	docs/reference/vigilia-processing.md \
	docs/reference/vigilia-publication.md \
	docs/user-guide/using-workflow-and-vigilia.md \
	README.md \
	docs/document-workflows.md \
	docs/demos/README.md \
	docs/demos/signal-parameter-sweep.md \
	docs/demos/retained-collection.md \
	docs/tutorials/README.md \
	docs/tutorials/knowledge-authoring.md \
	docs/tutorials/workflow-extension-programming.md \
	docs/tutorials/workflow-execution-and-composition.md \
	docs/tutorials/vigilia-specification-development.md \
	docs/vigilia-specification-manuals.md \
	docs/tutorials/ai-assisted-engineering.md \
	docs/tutorials/integrated-engineering-example.md \
	docs/tutorials/cpu-scheduling-verification.md \
	docs/tutorials/signal-processing-verification.md \
	docs/tutorials/statistical-verification.md \
	examples/cpu-scheduling/produce.py \
	examples/cpu-scheduling/reference.gaplog \
	examples/cpu-scheduling/vigilia/specifications/cpu.module.yml \
	examples/cpu-scheduling/vigilia.config \
	examples/statistical-processing/produce.py \
	examples/statistical-processing/reference.csv \
	examples/statistical-processing/vigilia/specifications/statistics.module.yml \
	examples/statistical-processing/vigilia.config \
	ci/tests/test-technical-tutorials.py \
	ci/tests/test-vigilia-manual-rendering.py \
	ci/tests/test-vigilia-processing.py \
	ci/tests/test-vigilia-process-utilities.py \
	examples/signal-processing/vigilia.config \
	examples/signal-processing/produce.py \
	examples/signal-processing/reference.csv \
	examples/signal-processing/presentation.json \
	examples/signal-processing/sweep.json \
	examples/signal-processing/vigilia/specifications/signal.module.yml \
	examples/processing-graph/vigilia.config \
	examples/processing-graph/processing.py \
	examples/processing-graph/reference.txt \
	examples/processing-graph/reference-offset.txt \
	examples/processing-graph/vigilia/specifications/graph.module.yml \
	docs/workflow-local-stage-execution.md \
	configured-workflows/automation-bash-completion.sh \
	configured-workflows/automation-commands \
	configured-workflows/automation-commands-ci.py \
	configured-workflows/automation-commands-document-workflows.py \
	configured-workflows/automation-commands-publication.py \
	configured-workflows/publication-workflows.py \
	configured-workflows/automation-commands-tutorials.py \
	configured-workflows/automation-commands-sweeps.py \
	configured-workflows/automation-commands-execution.py \
	configured-workflows/automation-commands-collections.py \
	configured-workflows/automation-commands-demos.py \
	configured-workflows/demo-workflows.py \
	configured-workflows/tutorial-workflows.py \
	configured-workflows/automation-commands-documentation \
	configured-workflows/automation-commands-git-rewrite.py \
	configured-workflows/automation-configuration \
	configured-workflows/automation-configuration-data/build_servers.yml \
	configured-workflows/automation-configuration-data/ci_artifacts.yml \
	configured-workflows/automation-configuration-data/node_configuration.yml \
	configured-workflows/automation-configuration-data/target_servers.yml \
	configured-workflows/automation-configuration-data/targets.yml \
	configured-workflows/automation-configuration-data/workflow_filenames.yml \
	configured-workflows/document-workflows.py \
	configured-workflows/ci_stage_plan.py \
	configured-workflows/workflow-project.pl \
	ci/tests/test-document-workflows.py \
	ci/tests/install-automation-configuration.sh \
	ci/preliminary-vigilia.config \
	ci/preliminary-specifications \
	ci/run-preliminary-specification.sh \
	ci/docker-suite.sh \
	ci/docker-suite.modules \
	ci/tests/test-docker-suite.py \
	ci/tests/test-exact-module-selection.sh \
	ci/tests/test-workflow-artifacts.py \
	ci/tests/test-workflow-python-cache.py \
	ci/tests/test-report-analysis.py \
	ci/validate-junit.py \
	ci/validate-run-metadata.py \
	ci/evidence.py \
	ci/tests/test-evidence-integrity.py

am__tar = ${AMTAR} chf - --format=posix "$$tardir"


maintainer-clean-local:
	$(RM) -r $(top_srcdir)/$(PACKAGE)-$(VERSION)
	$(RM) -f $(top_srcdir)/$(PACKAGE)-$(VERSION).tar.gz

clean-local:
	rm -rf $(top_srcdir)/neurospaces_cpan_modules
	rm -rf $(TMP_DIR)
	$(RM) -rf $(top_srcdir)/*.deb
	$(RM) -f $(top_srcdir)/*.changes
	$(RM) -f $(top_srcdir)/*.dsc
	$(RM) -f $(top_srcdir)/build_*.log
	$(RM) -rf $(top_srcdir)/*_BUILD/

dist-hook:
	test -n "$(HTML_UPLOAD_DIR)"
	case "$(HTML_UPLOAD_DIR)" in /*|*..*) false ;; *) true ;; esac
	$(srcdir)/install-sh -d $(distdir)/$(HTML_SOURCE_DIR)
	( cd $(distdir) && chmod -R u+w vigilia && bin/vigilia --output-html )
	rm -fr $(distdir)/$(HTML_UPLOAD_DIR)
	$(srcdir)/install-sh -d $(distdir)/$(HTML_UPLOAD_DIR)
	cp -R $(distdir)/$(HTML_SOURCE_DIR)/. $(distdir)/$(HTML_UPLOAD_DIR)/
	rm -rf $(distdir)/$(HTML_SOURCE_DIR)

install-data-local: neurospaces_cpan_modules

install-data-hook:
	@echo "workflow and vigilia installation finished"

neurospaces_cpan_modules: $(wildcard $(srcdir)/cpan/[0-9][0-9]*.tar.gz) $(srcdir)/cpan/cpan_install
	@echo "======================== Installing CPAN modules"
	( cd cpan ; ./cpan_install [0-9][0-9]*.gz )
	touch $(top_srcdir)/neurospaces_cpan_modules

test: check

TESTS = run_harness.sh

vigilia-html:
	( cd $(top_srcdir) && bin/vigilia --output-html )

html-upload-prepare: vigilia-html
	rm -fr $(HTML_UPLOAD_DIR)
	mkdir -p $(HTML_UPLOAD_DIR)
	cp -R $(top_srcdir)/$(HTML_SOURCE_DIR)/. $(HTML_UPLOAD_DIR)/

#t perhaps also add a target to check the syntax of all the html ?

html-upload: html-upload-prepare

website-clean:

website-prepare:

website-prepare-local:

website-upload: website-clean website-prepare html-upload

webcheck:

docs-level1:

docs-level2:

docs-level3: html-upload-prepare
	echo "Converted the regression tests to HTML"

docs-level4:

docs-level5:

docs-level6:

docs-level7:

docs: docs-level1 docs-level2 docs-level3 docs-level4 docs-level5 docs-level6 docs-level7

APP_NAME=workflow

# the pkg-src target must create pkg/$(APP_NAME)-$(VERSION).tar.gz
pkg-src: dist
	mkdir -p pkg
	cp $(PACKAGE)-$(VERSION).tar.gz pkg/$(PACKAGE)-$(VERSION).tar.gz


# Create a deb package
pkg-deb: dist
	nspkg-deb $(PACKAGE) $(VERSION)

pkg-rpm: dist
	nspkg-rpm $(PACKAGE) $(VERSION)

pkg-osx:
	nspkg-osx
