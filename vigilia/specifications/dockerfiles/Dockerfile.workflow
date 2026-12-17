FROM debian:bookworm

RUN apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update && \
    DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=3 upgrade -y && \
    rm -rf /var/lib/apt/lists/*
RUN apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update && \
    DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=3 install -y apt-utils && \
    rm -rf /var/lib/apt/lists/*
RUN apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update && \
    DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=3 install -y \
    locales && \
    rm -rf /var/lib/apt/lists/*

RUN apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update && \
    DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=3 install -y \
    automake \
    binutils-dev \
    build-essential \
    cpio \
    cscope \
    gawk \
    gcc \
    git \
    libsdl1.2-dev \
    libssl-dev \
    mesa-common-dev \
    net-tools \
    screen \
    socat \
    sudo && \
    rm -rf /var/lib/apt/lists/*

# removed from debian bookworm
# see https://www.reddit.com/r/debian/comments/14fjgus/need_help_installing_openjdk11_on_debian_12/
#    openjdk-11-jre-headless \

RUN apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update && \
    DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=3 install -y \
    chrpath \
    cryptsetup-bin \
    debianutils \
    diffstat \
    emacs \
    file \
    help2man \
    iputils-ping \
    libcurl4 \
    libegl1-mesa \
    liblz4-tool \
    pylint \
    python3-git \
    python3-jinja2 \
    python3-pexpect \
    python3-pip \
    python3-subunit \
    sqlite3 \
    texinfo \
    unzip \
    vim \
    wget \
    xterm \
    xz-utils \
    zstd && \
    rm -rf /var/lib/apt/lists/*

RUN apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update && \
    DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=3 install -y \
    libexpect-perl \
    libfile-chdir-perl \
    libfile-find-rule-perl-perl \
    libinline-perl \
    libipc-system-simple-perl \
    libjson-perl \
    libnet-ip-perl \
    libtoml-perl \
    libyaml-perl \
    grc && \
    rm -rf /var/lib/apt/lists/*

RUN apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update && \
    DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=3 install -y \
    efitools \
    gnu-efi \
    gnupg-pkcs11-scd \
    gnutls-bin \
    gpg \
    libengine-pkcs11-openssl \
    sbsigntool && \
    rm -rf /var/lib/apt/lists/*

RUN sed -i '/en_US.UTF-8/s/^# //g' /etc/locale.gen && locale-gen
ENV LANG en_US.UTF-8
ENV LANGUAGE en_US:en
ENV LC_ALL en_US.UTF-8

# make sure that bash history is forced with immediate history writes

RUN echo 'export PROMPT_COMMAND="history -a; history -n"' >> /etc/bash.bashrc

# note that the values given here are defaults, the --build-arg arguments on the command line may become the actual values

# create the test user inside the docker image

ARG GROUP_ID=1000
ARG USER_NAME=neurospaces
ARG USER_ID=1000

RUN groupadd --gid ${GROUP_ID} ${USER_NAME} \
    && useradd -ou ${USER_ID} -g ${USER_NAME} -d /home/${USER_NAME} ${USER_NAME} \
    && mkdir /home/${USER_NAME} \
    && chown -R ${USER_NAME}:${USER_NAME} /home/${USER_NAME}

RUN echo "${USER_NAME}     ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/${USER_NAME}

# create an additional test user inside the docker image

ARG GROUP_ID_2=1001
ARG USER_NAME_2=neurospaces2
ARG USER_ID_2=1001

RUN groupadd --gid ${GROUP_ID_2} ${USER_NAME_2} \
    && useradd -ou ${USER_ID_2} -g ${USER_NAME_2} -d /home/${USER_NAME_2} ${USER_NAME_2} \
    && mkdir /home/${USER_NAME_2} \
    && chown -R ${USER_NAME_2}:${USER_NAME_2} /home/${USER_NAME_2}

USER ${USER_NAME}
WORKDIR /home/${USER_NAME}

# make sure the user working directory exists

ARG WORKING_DIRECTORY=/home/${USER_NAME}

RUN mkdir --parents ${WORKING_DIRECTORY}

# populate the bash history with a few commands
RUN install -o neurospaces -g neurospaces -m 600 /dev/null /home/${USER_NAME}/.bash_history

RUN echo "# Preloaded workflow template commands" >> /home/${USER_NAME}/.bash_history \
    && echo "ls -a1" >> /home/${USER_NAME}/.bash_history \
    && echo "echo command 1" >> /home/${USER_NAME}/.bash_history \
    && echo "echo command 2" >> /home/${USER_NAME}/.bash_history

# RUN git clone git://git.kernel.org/pub/scm/linux/kernel/git/jejb/sbsigntools.git \
#     && cd sbsigntools \
#     && git fetch --all --tags \
#     && git checkout tags/v0.9.4 \
#     && ./autogen.sh \
#     && ./configure && make && sudo make install

# COPY --chown=${USER_NAME} ./image /home/${USER_NAME}/image/

RUN mkdir --parents /home/${USER_NAME}/projects/workflow-automation-engine/source/snapshots/master

# COPY --chown=${USER_NAME} /home/hugo/projects/workflow-automation-engine/source/snapshots/master /home/${USER_NAME}/projects/workflow-automation-engine/source/snapshots/master

COPY --chown=${USER_NAME} . /home/${USER_NAME}/projects/workflow-automation-engine/source/snapshots/master

