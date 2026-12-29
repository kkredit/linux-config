#!/usr/bin/env bash

cd "$(dirname "$0")" || exit

# shellcheck disable=SC1091
source helper_scripts/local-helpers.sh
# shellcheck disable=SC1091
source helper_scripts/bin-installs.sh

if $MAC; then
	# brew >= 4.6 defaults to asking "Do you want to proceed?" before
	# installs/upgrades; suppress it so the script runs unattended
	export HOMEBREW_NO_ASK=1
else
	UBU_REL=$(lsb_release -cs)
fi

# Adds a third-party apt repo signed by its own keyring. $1 names the keyring
# and .list file, $2 is the signing key URL, $3 the repo URI and suites.
function add_apt_repo {
	sudo install -d -m 0755 /etc/apt/keyrings
	curl -fsSL "$2" | sudo gpg --dearmor --yes -o /etc/apt/keyrings/"$1".gpg
	echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/$1.gpg] $3" |
		sudo tee /etc/apt/sources.list.d/"$1".list >/dev/null
	sudo-pkg-mgr update
}

## Install tools or packages in functions
## Functions are called at the end

# Update & exit
function install_update {
	if $MAC; then
		echo "==> Updating Homebrew..."
		brew update && brew upgrade
		brew cleanup
	else
		echo "==> Updating system packages..."
		sudo-pkg-mgr update && sudo-pkg-mgr upgrade -y
		sudo-pkg-mgr autoremove -y

		if ! $WSL && which snap &>/dev/null; then
			echo "==> Refreshing snaps..."
			sudo snap refresh
		fi
	fi

	if which npm &>/dev/null; then
		echo "==> Updating global npm packages..."
		npm update -g
	fi

	if which cargo &>/dev/null; then
		echo "==> Updating cargo-installed binaries..."
		if ! cargo install-update --version &>/dev/null; then
			echo "Installing cargo-update first..."
			cargo install cargo-update
		fi
		cargo install-update -a
	fi

	install_binaries
}

# Refresh the binaries downloaded by hand into ~/bin, which no package manager
# tracks. Only tools already present are refreshed, so this never installs
# something new. Skips the tools brew owns on Mac.
function install_binaries {
	echo "==> Refreshing ~/bin binaries..."
	local BIN
	for BIN in nvim cht.sh git-secrets lein tflint vale; do
		[ -e ~/bin/"$BIN" ] || continue
		case $BIN in
		nvim) $MAC || install_nvim ;;
		cht.sh) install_cheat ;;
		git-secrets) install_gitsecrets ;;
		lein) install_lein ;;
		tflint) $MAC || install_tflint ;;
		vale) $MAC || install_vale ;;
		esac
	done
	refresh_submodule_bins
}

# Basic tools
function install_basic {
	if $MAC; then
		[ -f ~/.dircolors ] || git clone https://github.com/gibbling666/dircolors.git ~/.dircolors
		brew install \
			bash \
			grep \
			coreutils \
			dos2unix \
			gnu-sed \
			wget \
			vim \
			neovim \
			git \
			git-absorb \
			tmux \
			lynx \
			tree \
			htop \
			ncdu \
			shellcheck \
			shfmt \
			starship \
			ripgrep \
			autojump \
			asdf \
			alacritty \
			ghostty
		brew install --cask iterm2 amethyst
		echo "$(brew --prefix)/bin/bash" | sudo tee -a /private/etc/shells
		sudo chpass -s "$(brew --prefix)/bin/bash" "$(whoami)"
	else
		sudo-pkg-mgr install -y \
			vim \
			git \
			cmake \
			\
			tmux \
			lynx \
			curl \
			tree \
			net-tools \
			htop \
			ncdu \
			pdfgrep \
			screen \
			dos2unix \
			inotify-tools \
			shellcheck \
			shfmt \
			ripgrep \
			gnome-tweaks \
			autojump \
			entr \
			unzip \
			ghostty

		# sudo add-apt-repository ppa:neovim-ppa/stable -y
		# sudo apt update
		# sudo-pkg-mgr install -y \
		# neovim
		install_nvim

		which starship &>/dev/null || sh -c "$(curl -fsSL https://starship.rs/install.sh)"
	fi
}

function install_nvim {
	local NVIM_ARCH
	case $(uname -m) in
	x86_64) NVIM_ARCH=x86_64 ;; aarch64 | arm64) NVIM_ARCH=arm64 ;; armv7l) NVIM_ARCH=armv7 ;;
	*)
		echo "No nvim appimage is published for $(uname -m)" >&2
		return 1
		;;
	esac
	download_bin nvim \
		"https://github.com/neovim/neovim/releases/latest/download/nvim-linux-${NVIM_ARCH}.appimage"
}

# Other tools

function install_dev {
	if $MAC; then
		brew install \
			gh \
			pre-commit \
			gcc \
			make \
			cmake \
			lcov \
			jq \
			tfsec \
			scc
	else
		sudo-pkg-mgr install -y \
			gh \
			gcc \
			g++ \
			make \
			lcov \
			jq \
			pre-commit \
			jc
		# libc6-dev-i386 \
		sudo snap install \
			scc
	fi

	# https://github.com/modem-dev/hunk
	if which npm &>/dev/null; then
		npm install -g hunkdiff
	else
		echo "npm not found; install node first to install hunk"
	fi
}

function install_graphite {
	if $MAC; then
		brew install withgraphite/tap/graphite
		gt completion >>~/.zsh/_gt
	fi
}

function install_utilities {
	if [[ $(which cargo) ]]; then
		cargo install \
			pipe-rename \
			procs \
			shy \
			zellij
		cargo install --git https://github.com/jez/barchart.git
	fi

	if $MAC; then
		brew install bat fd eza ffmpeg poppler ocrmypdf
	else
		sudo-pkg-mgr install -y bat fd-find eza ffmpeg poppler-utils ocrmypdf
	fi
}

function install_cheat {
	download_bin cht.sh https://cht.sh/:cht.sh
}

function install_silicon {
	sudo-pkg-mgr install expat
	sudo-pkg-mgr install libxml2-dev
	sudo-pkg-mgr install pkg-config libasound2-dev libssl-dev cmake libfreetype6-dev libexpat1-dev \
		libxcb-composite0-dev
	cargo install silicon
}

function install_gitsecrets {
	download_bin git-secrets \
		https://raw.githubusercontent.com/awslabs/git-secrets/master/git-secrets
}

if has_arg "vscode"; then
	if $MAC; then
		brew install --cask visual-studio-code
	else
		sudo snap install code --classic
	fi
	code --install-extension <system_files/VSCode/extensions.txt
fi

function install_fonts {
	if $MAC; then
		fonts_dir="${HOME}/Library/Fonts"
	else
		fonts_dir="${HOME}/.local/share/fonts"
	fi
	mkdir -p "${fonts_dir}"

	# Nerd fonts — latest v3.x release
	nerd_fonts_tag="$(curl -s https://api.github.com/repos/ryanoasis/nerd-fonts/releases \
		| grep -oE '"tag_name": "v3\.[0-9]+\.[0-9]+"' | head -1 | cut -d'"' -f4)"
	if [ -z "$nerd_fonts_tag" ]; then
		echo "Could not determine latest v3 nerd-fonts release; falling back to v3.4.0"
		nerd_fonts_tag="v3.4.0"
	fi
	for font in FiraCode Hack; do
		file_url="https://github.com/ryanoasis/nerd-fonts/releases/download/${nerd_fonts_tag}/${font}.zip"
		echo "wget  ${file_url} -O ${font}.zip"
		wget "${file_url}" -O "${font}.zip"
		unzip ${font}.zip -d $font
		for otf in "$font"/*.?tf; do
			cp "$otf" "$fonts_dir"/
		done
		rm -rf $font ${font}.zip
	done

	# ArgVu
	file_path="${HOME}/.local/share/fonts/ArgVuSansMono-Regular-8.2.otf"
	file_url="https://github.com/christianvoigt/argdown/raw/master/packages/ArgVu/ArgVuSansMono-Regular-8.2.otf"
	if [ ! -e "${file_path}" ]; then
		echo "wget -O $file_path $file_url"
		wget -O "${file_path}" "${file_url}"
	else
		echo "Found existing file $file_path"
	fi

	if ! $MAC; then
		echo "fc-cache -f"
		fc-cache -f
	fi

	if $WSL; then
		choco install firacode
		echo "Download and install ArgVu from https://github.com/christianvoigt/argdown/raw/master/packages/ArgVu/ArgVuSansMono-Regular-8.2.otf"
	fi
}

function install_git {
	if ! $MAC; then
		# This adds a new remote repo that hosts more up-to-date versions of git
		sudo add-apt-repository ppa:git-core/ppa
		sudo-pkg-mgr update && sudo-pkg-mgr upgrade git -y

		# Install git-extras
		sudo-pkg-mgr install -y git-extras
		sudo rm "$(which git-alias)" # My 'alias' alias is better!
	fi
}

function install_writing {
	sudo-pkg-mgr install -y \
		aspell \
		aiksaurus \
		python3-proselint \
		pandoc
	install_vale
}

function install_vale {
	if $MAC; then
		brew install vale
		return
	fi

	local URL TMP
	URL=$(gh_latest_asset vale-cli/vale 'vale_[^/]*_Linux_64-bit\.tar\.gz')
	TMP=$(mktemp -d)
	mkdir -p ~/bin
	curl -fsSL "$URL" | tar -xz -C "$TMP" vale && install -m 755 "$TMP"/vale ~/bin/vale
	rm -rf "$TMP"
}

function install_pandoc {
	URL=$(gh_latest_asset jgm/pandoc 'pandoc-[^/]*-amd64\.deb')
	wget -q --show-progress "$URL"
	sudo dpkg -i pandoc-*-amd64.deb
	rm pandoc-*-amd64.deb
}

function install_keys {
	sudo-pkg-mgr install -y \
		gnome-tweaks
	gnome-tweaks &
	echo
	echo "Now go to keyboard -> additional layout options"
	echo
	echo "For pointer speed, do something like"
	echo "  xinput list; xinput list-props \"Your touchpad\";"
	echo "  xinput set-prop \"Your touchpad\" \"Accel setting\""
	echo "see also https://superuser.com/questions/229839/reduce-laptop-touch-pad-sensitivity-in-ubuntu"
}

function install_bash {
	# Map /bin/sh to /bin/bash
	if [[ ! -f /bin/sh.bak ]]; then
		sudo mv /bin/sh /bin/sh.bak
		sudo ln -s /bin/bash /bin/sh
	fi
}

function install_zsh {
	if $MAC; then
		brew install zsh
	else
		sudo-pkg-mgr install zsh
	fi

	# Download git completion files
	mkdir -p ~/.zsh
	curl -o ~/.zsh/git-completion.bash https://raw.githubusercontent.com/git/git/master/contrib/completion/git-completion.bash
	curl -o ~/.zsh/_git https://raw.githubusercontent.com/git/git/master/contrib/completion/git-completion.zsh

	if [[ "zsh" != "$SHELL" ]]; then
		which zsh | sudo tee -a /etc/shells
		chsh -s "$(which zsh)"
	fi
}

function install_rvm {
	sudo-pkg-mgr install -y \
		software-properties-common

	sudo apt-add-repository -y ppa:rael-gc/rvm
	sudo-pkg-mgr update
	sudo-pkg-mgr install -y \
		rvm

	sudo usermod -a -G rvm "$USER"
	echo
	echo "Set 'Terminal preferences > Command' to run as a login shell"
	echo "Reboot before you use RVM"
	echo
}

function install_ruby {
	if [[ ! $(which rvm) ]]; then
		echo "Install RVM first"
		exit 1
	fi

	rvm install ruby-head
	rvm install "$RUBY_VERSION"
	rvm --default use "$RUBY_VERSION"
}

function install_gems {
	sudo-pkg-mgr install -y \
		ruby-dev \
		ruby"$(ruby -e 'puts RUBY_VERSION[/\d+\.\d+/]')"-dev

	rvm @global 'do' gem install \
		bundler \
		solargraph
}

function install_postman {
	sudo snap install postman
}

function install_mysql {
	sudo-pkg-mgr install -y \
		libmysqlclient-dev
	echo "MySQL Workbench is not in the Ubuntu archive; get the .deb from"
	echo "  https://dev.mysql.com/downloads/workbench/"
}

function install_postgresql {
	sudo-pkg-mgr install -y \
		libpq-dev \
		postgresql-client-common \
		postgresql-client \
		postgresql
	echo "If running with Ruby on Rails, do a"
	echo "  \"gem install pg -v '1.1.4' --source 'https://rubygems.org'\""
	echo
	echo "To run, do"
	echo "  \"sudo service postgresql start\""
	echo "  \"sudo -u postgres psql -c \"ALTER USER postgres PASSWORD 'postgres';\""
	echo "  <do stuff>"
	echo "  \"sudo service postgresql stop\""
	echo "To test, do"
	echo "  \"psql -p 5432 -h localhost -U postgres\""
}

function install_node {
	if $MAC; then
		brew install node
	else
		curl -fsSL https://deb.nodesource.com/setup_24.x | sudo bash -
		sudo-pkg-mgr install -y nodejs

		# Use a user-owned global prefix so 'npm install -g' / 'npm update -g'
		# work without sudo and don't get clobbered by nodejs package upgrades.
		mkdir -p "$HOME/.npm-global"
		npm config set prefix "$HOME/.npm-global"
		if ! grep -q '\.npm-global/bin' ~/.profile; then
			# shellcheck disable=SC2016
			echo 'export PATH="$HOME/.npm-global/bin:$PATH"' >>~/.profile
		fi
		export PATH="$HOME/.npm-global/bin:$PATH"
		sudo chown -R "$USER":"$(id -gn "$USER")" ~/.config

		sudo-pkg-mgr autoremove -y
	fi
}

function install_react {
	if [[ "" == $(which npm) ]]; then
		echo "install node first; '$0 node'"
		exit 1
	fi
	npm install -g create-react-app
}

function install_yarn {
	if $MAC; then
		brew install yarn
	else
		add_apt_repo yarn https://dl.yarnpkg.com/debian/pubkey.gpg \
			"https://dl.yarnpkg.com/debian/ stable main"
		if which nvm &>/dev/null; then
			sudo-pkg-mgr install -y --no-install-recommends yarn
		else
			sudo-pkg-mgr install -y yarn
		fi
	fi
	yarn global add yarn-completions
}

function install_argdown {
	if [[ "" == $(which npm) ]]; then
		echo "install node first; '$0 node'"
		exit 1
	fi
	# Should not need sudo
	sudo npm install -g @argdown/cli
}

function install_golang {
	if $MAC; then
		brew install go
	else
		local URL FILE INST_DIR
		URL="https://go.dev/$(curl -s https://go.dev/dl/ | grep "linux-amd64.tar.gz" | head -1 | cut -d\" -f4)"
		FILE="$(echo "$URL" | rev | cut -d/ -f1 | rev)"
		INST_DIR=/usr/local

		echo "Downloading $URL..."
		wget -q --show-progress "$URL"
		echo "Untarring $FILE into $INST_DIR..."
		sudo tar -C $INST_DIR -xzf "$FILE"
		rm "$FILE"

		if echo "$PATH" | grep -vq "/go/bin"; then
			echo "Adding $INST_DIR/go/bin to ~/.profile..."
			echo "export PATH=\$PATH:$INST_DIR/go/bin" >>~/.profile
			echo "Run 'export PATH=\$PATH:$INST_DIR/go/bin'"
			export PATH=$PATH:$INST_DIR/go/bin
			local GOPATH
			GOPATH=$(go env GOPATH)
			echo "Adding $GOPATH/bin to ~/.profile..."
			echo "export PATH=\$PATH:$GOPATH/bin" >>~/.profile
			echo "Run 'export PATH=\$PATH:$GOPATH/bin'"
			export PATH=$PATH:$GOPATH/bin
		fi
	fi

	go install golang.org/x/tools/cmd/goimports@latest
	go install github.com/golobby/repl@latest
	go install github.com/golobby/repl@latest
	if $MAC; then
		brew install golang-migrate
	fi
	git clone https://github.com/ryboe/q "$(go env GOPATH)"/src/q
}

function install_haskell {
	# ghcup installs GHC, cabal, stack and HLS
	curl --proto '=https' --tlsv1.2 -sSf https://get-ghcup.haskell.org | sh
}

function install_lean {
	# elan manages Lean toolchains and provides lean and lake
	curl --proto '=https' --tlsv1.2 -sSf \
		https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh |
		sh -s -- -y --default-toolchain stable
}

function install_rust {
	# pkg-config + libssl-dev are needed by many cargo crates (openssl-sys, etc.)
	sudo-pkg-mgr install -y build-essential pkg-config libssl-dev
	curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
}

function install_clojure {
	sudo apt-get install -y \
		curl \
		rlwrap

	install_lein

	which java || sudo apt-get install -y default-jdk

	curl -fLO https://github.com/clojure/brew-install/releases/latest/download/linux-install.sh
	chmod +x linux-install.sh
	sudo ./linux-install.sh
	rm ./linux-install.sh
}

function install_lein {
	download_bin lein \
		https://raw.githubusercontent.com/technomancy/leiningen/stable/bin/lein
}

function install_python {
	if $MAC; then
		brew install python pipx uv
	else
		# The system Python is externally managed (PEP 668), so Python tools
		# come from apt or pipx
		sudo-pkg-mgr install -y python3-pip python-is-python3 python3-venv pipx \
			virtualenvwrapper

		# Virtual environments: see https://realpython.com/python-virtual-environments-a-primer/
		if ! grep -q 'virtualenvwrapper\.sh' ~/.profile; then
			echo '[ -f /usr/share/virtualenvwrapper/virtualenvwrapper.sh ] && . /usr/share/virtualenvwrapper/virtualenvwrapper.sh' >>~/.profile
		fi

		curl -LsSf https://astral.sh/uv/install.sh | sh
	fi

	# Fallback 'python' -> python3 for platforms without python-is-python3 (e.g. macOS).
	# ~/.local/bin is at the end of PATH, so any real python or active venv wins.
	if ! command -v python &>/dev/null && command -v python3 &>/dev/null; then
		mkdir -p ~/.local/bin
		ln -sf "$(command -v python3)" ~/.local/bin/python
	fi

	curl -sSL https://install.python-poetry.org | python3 -
	poetry completions bash >>~/.bash_completion
	mkdir -p ~/.zfunc
	poetry completions zsh >~/.zfunc/_poetry
}

function install_grip {
	if [[ "" == $(which pipx) ]]; then
		echo "install pipx first; '$0 python'"
		exit 1
	fi
	pipx install grip
}

function install_drawio {
	URL=$(gh_latest_asset jgraph/drawio-desktop 'drawio-amd64-[^/]*\.deb')
	wget -q --show-progress "$URL"
	sudo dpkg -i drawio-amd64-*.deb
	sudo apt --fix-broken install -y
	rm drawio-amd64-*.deb
}

function install_latex {
	sudo-pkg-mgr install -y \
		texlive-latex-base \
		texlive-latex-extra \
		texlive-science \
		texlive-xetex \
		texlive-publishers \
		latexmk
	#texlive-generic-extra
}

function install_texstudio {
	if $WSL; then
		if [[ ! $(which xelatex) ]]; then
			echo "Install latex first"
			exit 1
		fi

		sudo-pkg-mgr install -y \
			texstudio
	else # Windows
		choco install texstudio
		wget http://mirror.ctan.org/systems/texlive/tlnet/install-tl-windows.exe
		mv install-tl-windows.exe "$WSL_DKTP"/
		run_cmd "$(wslpath -w "$WSL_DKTP"/install-tl-windows.exe)"
		rm "$WSL_DKTP"/install-tl-windows.exe
	fi
}

function install_docker {
	if $MAC; then
		brew install --cask docker # docker desktop and docker cli
		brew install docker-compose
	else
		# https://docs.docker.com/engine/install/ubuntu/
		sudo-pkg-mgr install -y ca-certificates curl
		# Drop any unsigned entry left by add-apt-repository
		sudo rm -f /etc/apt/sources.list.d/archive_uri-https_download_docker_com_linux_ubuntu-*.list
		add_apt_repo docker https://download.docker.com/linux/ubuntu/gpg \
			"https://download.docker.com/linux/ubuntu $UBU_REL stable"
		sudo-pkg-mgr install -y \
			docker-ce \
			docker-ce-cli \
			containerd.io \
			docker-buildx-plugin \
			docker-compose-plugin

		# Docker installation process should create group 'docker'
		# sudo groupadd docker
		sudo usermod -aG docker "$USER"
	fi
}

function install_terraform {
	if $MAC; then
		# Official HashiCorp tap for terraform
		# https://developer.hashicorp.com/terraform/install
		brew tap hashicorp/tap
		brew install hashicorp/tap/terraform
	else
		# Terraform: official HashiCorp apt repository
		# https://developer.hashicorp.com/terraform/install
		sudo-pkg-mgr install -y gnupg curl
		add_apt_repo hashicorp https://apt.releases.hashicorp.com/gpg \
			"https://apt.releases.hashicorp.com $UBU_REL main"
		sudo-pkg-mgr install -y terraform
	fi

	install_tflint
}

# Downloads the official release binary, verifying attestation + checksum
# https://github.com/terraform-linters/tflint
function install_tflint {
	if $MAC; then
		# tflint is in homebrew-core
		brew install tflint
		return
	fi

	if ! which gh &>/dev/null; then
		echo "tflint install needs 'gh' for attestation verification; install gh first ('$0 dev')" >&2
		return 1
	fi
	local TFLINT_ARCH TFLINT_TMP TFLINT_STATUS
	case $(uname -m) in
	x86_64) TFLINT_ARCH=amd64 ;; aarch64 | arm64) TFLINT_ARCH=arm64 ;;
	*)
		echo "No tflint release is published for $(uname -m)" >&2
		return 1
		;;
	esac
	TFLINT_TMP=$(mktemp -d)
	(
		set -e
		cd "$TFLINT_TMP"
		curl -sSLO "https://github.com/terraform-linters/tflint/releases/latest/download/tflint_linux_${TFLINT_ARCH}.zip"
		curl -sSLO "https://github.com/terraform-linters/tflint/releases/latest/download/checksums.txt"
		gh attestation verify checksums.txt -R terraform-linters/tflint
		sha256sum --ignore-missing -c checksums.txt
		unzip "tflint_linux_${TFLINT_ARCH}.zip"
		mkdir -p ~/bin
		install -c -v tflint ~/bin/
	)
	TFLINT_STATUS=$?
	[ $TFLINT_STATUS -eq 0 ] || echo "tflint install failed; keeping existing ~/bin/tflint" >&2
	rm -rf "$TFLINT_TMP"
	return $TFLINT_STATUS
}

function install_wireshark {
	# Wireshark
	if $WSL; then
		sudo-pkg-mgr install -y wireshark
		sudo dpkg-reconfigure wireshark-common
		sudo usermod -a -G wireshark "$USER"
		echo
		echo "Log out and back in before you use wireshark"
		echo
	else
		choco install -y winpcap wireshark
	fi
}

function install_enpass {
	if $MAC; then
		brew install --cask enpass
	else
		add_apt_repo enpass https://apt.enpass.io/keys/enpass-linux.key \
			"https://apt.enpass.io/ stable main"
		sudo-pkg-mgr install -y enpass
		xdg-open https://www.enpass.io/downloads/#extensions
		echo "NOTICE: Install the Firefox extension from the browser."
	fi
}

function install_signal {
	if $MAC; then
		brew install --cask signal
	else
		# Signal publishes a single 'xenial' suite for every Ubuntu release
		sudo rm -f /etc/apt/sources.list.d/signal-xenial.list
		add_apt_repo signal https://updates.signal.org/desktop/apt/keys.asc \
			"https://updates.signal.org/desktop/apt xenial main"
		sudo-pkg-mgr install -y signal-desktop
	fi
}

function install_sonarqube {
	sudo mkdir -p /opt/sonarqube
	sudo chown "$USER":"$USER" -R /opt/sonarqube

	URL="https://binaries.sonarsource.com/Distribution/sonarqube/sonarqube-$(gh_latest_tag SonarSource/sonarqube).zip"
	wget -q --show-progress "$URL"
	FILE=$(ls sonarqube-*.zip)
	if [[ "" == "$FILE" ]]; then
		echo "SonarQube download failed; update URL determination command"
		echo "URL: $URL"
		exit 1
	fi
	unzip "$FILE" -d /opt/sonarqube
	rm "$FILE"

	URL="https://binaries.sonarsource.com/Distribution/sonar-scanner-cli/sonar-scanner-cli-$(gh_latest_tag SonarSource/sonar-scanner-cli)-linux-x64.zip"
	wget -q --show-progress "$URL"
	FILE=$(ls sonar-scanner-cli-*.zip)
	if [[ "" == "$FILE" ]]; then
		echo "SonarScanner download failed; update URL determination command"
		echo "URL: $URL"
		exit 1
	fi
	unzip "$FILE" -d /opt/sonarqube
	rm "$FILE"
}

function install_chrome {
	if $MAC; then
		brew install --cask google-chrome
	else
		# The .deb sets up Google's signed apt repo for future updates
		wget -q --show-progress https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
		sudo-pkg-mgr install -y ./google-chrome-stable_current_amd64.deb
		rm google-chrome-stable_current_amd64.deb
	fi
}

function install_glow {
	URL=$(gh_latest_asset charmbracelet/glow 'glow_[^/]*_amd64\.deb')
	wget -q --show-progress "$URL"
	FILE=$(ls glow_*_amd64.deb)
	if [[ "" == "$FILE" ]]; then
		echo "Glow package download failed; update URL determination command"
		echo "URL: $URL"
		exit 1
	fi
	sudo dpkg -i "$FILE"
	rm "$FILE"
}

function install_awscli {
	if $MAC; then
		brew install awscli
	else
		curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "awscliv2.zip"
		unzip awscliv2.zip
		UPDATE=$(which aws &>/dev/null && echo '--update' || echo '')
		sudo ./aws/install "$UPDATE"
		aws --version
		rm -r awscliv2.zip aws
	fi
}

function install_awseb {
	sudo-pkg-mgr install -y \
		build-essential zlib1g-dev libssl-dev libncurses-dev \
		libffi-dev libsqlite3-dev libreadline-dev libbz2-dev
	git clone https://github.com/aws/aws-elastic-beanstalk-cli-setup.git
	./aws-elastic-beanstalk-cli-setup/scripts/bundled_installer
	rm -rf ./aws-elastic-beanstalk-cli-setup
	if ! grep -q "ebcli" ~/.profile; then
		# shellcheck disable=SC2016
		echo 'export PATH="~/.ebcli-virtual-env/executables:$PATH"' >>~/.profile
		echo 'Execute "source ~/.profile" to use eb.'
	fi
}

function install_awssam {
	if ! which docker &>/dev/null; then
		echo "The AWS SAM CLI requires Docker. See"
		echo "https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/serverless-sam-cli-install.html"
		exit 1
	fi
	wget -q --show-progress "https://github.com/aws/aws-sam-cli/releases/latest/download/aws-sam-cli-linux-x86_64.zip"
	sha256sum aws-sam-cli-linux-x86_64.zip

	echo "Does the above SHA256 hash match the value expected according to the release notes?"
	echo "https://github.com/aws/aws-sam-cli/releases/latest"
	echo "[enter to continue, Ctrl-C to quit...]"
	read -rs

	unzip aws-sam-cli-linux-x86_64.zip -d sam-installation
	sudo ./sam-installation/install
	sam --version
	rm -rf sam-installation aws-sam-cli-linux-x86_64.zip
}

function install_elm {
	curl -L -o elm.gz https://github.com/elm/compiler/releases/download/0.19.1/binary-for-linux-64-bit.gz
	gunzip elm.gz
	chmod +x elm
	mv elm ~/bin
	elm --help
	if which yarn &>/dev/null; then
		yarn global add create-elm-app elm-format elm-test elm-analyse
	fi
}

function install_slacknzoom {
	if $MAC; then
		brew install --cask slack
		brew install --cask zoom
	else
		sudo snap install slack --classic

		wget https://zoom.us/client/latest/zoom_amd64.deb
		sudo apt install ./zoom_amd64.deb
		rm ./zoom_amd64.deb
	fi
}

function install_tlaplus {
	local TOOLBOX
	if $MAC; then
		TOOLBOX='TLAToolbox-[^/]*-macosx\.cocoa\.x86_64\.zip'
	else
		TOOLBOX='TLAToolbox-[^/]*-linux\.gtk\.x86_64\.zip'
	fi
	curl -fL "$(gh_latest_asset tlaplus/tlaplus "$TOOLBOX")" -o "TLAToolbox.zip"
	unzip "TLAToolbox.zip"

	mkdir -p ~/bin/lib
	curl -fL https://github.com/tlaplus/tlaplus/releases/latest/download/tla2tools.jar \
		-o ~/bin/lib/tla2tools.jar
}

# Godot editor plus its export templates, pinned to the version ../untitled
# targets (override with GODOT_VERSION), and the Node/pnpm tooling it runs with.
# Downloads are checked against the release's SHA512-SUMS.txt.
function install_gamedev {
	local VER=${GODOT_VERSION:-4.7.2}
	local BASE="https://github.com/godotengine/godot/releases/download/${VER}-stable"
	local EDITOR TPL_DIR GODOT_TMP GODOT_STATUS
	if $MAC; then
		EDITOR="Godot_v${VER}-stable_macos.universal.zip"
		TPL_DIR="$HOME/Library/Application Support/Godot/export_templates/${VER}.stable"
	else
		case $(uname -m) in
		x86_64) EDITOR="Godot_v${VER}-stable_linux.x86_64.zip" ;;
		aarch64 | arm64) EDITOR="Godot_v${VER}-stable_linux.arm64.zip" ;;
		*)
			echo "No Godot build is published for $(uname -m)" >&2
			return 1
			;;
		esac
		TPL_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/godot/export_templates/${VER}.stable"
	fi

	GODOT_TMP=$(mktemp -d)
	(
		set -e
		cd "$GODOT_TMP"
		curl -fsSLO "$BASE/SHA512-SUMS.txt"

		echo "==> Installing Godot $VER..."
		curl -fL -O "$BASE/$EDITOR"
		grep " $EDITOR\$" SHA512-SUMS.txt | shasum -a 512 -c -
		mkdir editor
		unzip -q "$EDITOR" -d editor
		if $MAC; then
			rm -rf /Applications/Godot.app
			mv editor/Godot.app /Applications/
		else
			mkdir -p ~/bin
			install -m 755 editor/Godot_v"${VER}"-stable_linux.* ~/bin/godot
		fi

		if [ -f "$TPL_DIR/version.txt" ]; then
			echo "==> Godot $VER export templates already installed"
		else
			echo "==> Installing Godot $VER export templates (~1.3 GB)..."
			local TPL="Godot_v${VER}-stable_export_templates.tpz"
			curl -fL -O "$BASE/$TPL"
			grep " $TPL\$" SHA512-SUMS.txt | shasum -a 512 -c -
			unzip -q "$TPL" -d tpl
			mkdir -p "$(dirname "$TPL_DIR")"
			rm -rf "$TPL_DIR"
			mv tpl/templates "$TPL_DIR"
		fi
	)
	GODOT_STATUS=$?
	rm -rf "$GODOT_TMP"
	if [ $GODOT_STATUS -ne 0 ]; then
		echo "Godot install failed" >&2
		return $GODOT_STATUS
	fi

	# The project's dev scripts need Node 20+ and are run with pnpm
	if ! which node &>/dev/null || [ "$(node -p 'process.versions.node.split(".")[0]')" -lt 20 ]; then
		install_node
	fi
	which pnpm &>/dev/null || npm install -g pnpm
}

## Special function: setup on a new machine
function install_setup {
	install_update
	install_enpass
	install_git
	install_basic
	install_python
	install_rust
	install_node
	install_yarn
	install_golang
	install_dev
	install_utilities
	install_fonts
	install_zsh
}

## Call specified functions
for FUNC in $(declare -F | cut -d' ' -f3); do
	if has_arg "${FUNC/install_/}"; then
		eval "$FUNC"
	fi
done
