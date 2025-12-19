import os, platform, subprocess, dotbot, sys

class Brew(dotbot.Plugin):
    _brewDirective = "brew"
    _caskDirective = "cask"
    _tapDirective = "tap"
    _brewFileDirective = "brewfile"

    def can_handle(self, directive):
        return directive in (self._tapDirective, self._brewDirective, self._caskDirective, self._brewFileDirective)

    def handle(self, directive, data):
        if directive == self._tapDirective:
            self._bootstrap_brew()
            return self._tap(data)
        if directive == self._brewDirective:
            self._bootstrap_brew()
            return self._process_data("brew install", data)
        if directive == self._caskDirective:
            if sys.platform.startswith("darwin"):
                self._bootstrap_cask()
                return self._process_data("brew install --cask", data)
            else:
                return True
        if directive == self._brewFileDirective:
            self._bootstrap_brew()
            self._bootstrap_cask()
            return self._install_bundle(data)
        raise ValueError('Brew cannot handle directive %s' % directive)

    def _tap(self, tap_list):
        cwd = self._context.base_directory()
        log = self._log
        with open(os.devnull, 'w') as devnull:
            stdin = stdout = stderr = devnull
            for tap in tap_list:
                log.info("Tapping %s" % tap)
                cmd = "brew tap %s" % (tap)
                result = subprocess.call(cmd, shell=True, cwd=cwd)

                if result != 0:
                    log.warning('Failed to tap [%s]' % tap)
                    return False
            return True

    def _process_data(self, install_cmd, data):
        success = self._install(install_cmd, data)
        if success:
            self._log.info('All packages have been installed')
        else:
            self._log.error('Some packages were not installed')
        return success

    def _install(self, install_cmd, packages_list):
        cwd = self._context.base_directory()
        log = self._log
        with open(os.devnull, 'w') as devnull:
            stdin = stdout = stderr = devnull
            for package in packages_list:
                if install_cmd == 'brew install':
                    cmd = "brew ls --versions %s" % package
                else:
                    cmd = "brew cask ls --versions %s" % package
                isInstalled = subprocess.call(cmd, shell=True, stdin=stdin, stdout=stdout, stderr=stderr, cwd=cwd)
                if isInstalled != 0:
                    log.info("Installing %s" % package)
                    cmd = "%s %s" % (install_cmd, package)
                    result = subprocess.call(cmd, shell=True, cwd=cwd)
                    if result != 0:
                        log.warning('Failed to install [%s]' % package)
                        return False
            return True

    def _install_bundle(self, brew_files):
        cwd = self._context.base_directory()
        log = self._log

        # Install all Brewfiles
        with open(os.devnull, 'w') as devnull:
            stdin = stdout = stderr = devnull
            for f in brew_files:
                log.info("Installing from file %s" % f)
                cmd = "brew bundle --file=%s" % f
                result = subprocess.call(cmd, shell=True, cwd=cwd)

                if result != 0:
                    log.warning('Failed to install file [%s]' % f)
                    return False

        # Cleanup: merge all Brewfiles and remove unlisted packages
        log.info("Running Homebrew cleanup...")
        merged_brewfile = self._merge_brewfiles(brew_files)

        try:
            self._cleanup_homebrew(merged_brewfile)
        finally:
            # Clean up temporary merged file
            if os.path.exists(merged_brewfile):
                os.remove(merged_brewfile)

        return True

    def _merge_brewfiles(self, brew_files):
        """Merge multiple Brewfiles into a single temporary file."""
        cwd = self._context.base_directory()
        merged_path = os.path.join(cwd, '.Brewfile.merged')

        with open(merged_path, 'w') as merged_file:
            for f in brew_files:
                brewfile_path = os.path.join(cwd, f)
                if os.path.exists(brewfile_path):
                    with open(brewfile_path, 'r') as source:
                        merged_file.write(f"# From {f}\n")
                        merged_file.write(source.read())
                        merged_file.write("\n\n")

        return merged_path

    def _cleanup_homebrew(self, merged_brewfile):
        """Run comprehensive Homebrew cleanup with visible output."""
        cwd = self._context.base_directory()
        log = self._log

        # 1. Show what will be removed (dry-run)
        log.info("Checking for packages to remove...")
        cmd = f"brew bundle cleanup --file={merged_brewfile}"
        subprocess.call(cmd, shell=True, cwd=cwd)

        # 2. Remove packages not in Brewfile
        log.info("Removing packages not in Brewfile(s)...")
        cmd = f"brew bundle cleanup --force --file={merged_brewfile}"
        result = subprocess.call(cmd, shell=True, cwd=cwd)
        if result != 0:
            log.warning('Brewfile cleanup encountered issues')

        # 3. Remove orphaned dependencies
        log.info("Removing orphaned dependencies...")
        cmd = "brew autoremove"
        result = subprocess.call(cmd, shell=True, cwd=cwd)
        if result != 0:
            log.warning('Autoremove encountered issues')

        # 4. Clean Homebrew cache
        log.info("Cleaning Homebrew cache...")
        cmd = "brew cleanup"
        result = subprocess.call(cmd, shell=True, cwd=cwd)
        if result != 0:
            log.warning('Cache cleanup encountered issues')

        return True

    def _bootstrap(self, cmd):
        with open(os.devnull, 'w') as devnull:
            stdin = stdout = stderr = devnull
            subprocess.call(cmd, shell=True, stdin=stdin, stdout=stdout, stderr=stderr,
                            cwd=self._context.base_directory())

    def _bootstrap_brew(self):
        link = "https://raw.githubusercontent.com/Homebrew/install/master/install.sh"
        cmd = """hash brew || /bin/bash -c "$(curl -fsSL {0})";
              brew update""".format(link)
        self._bootstrap(cmd)

    def _bootstrap_cask(self):
        self._bootstrap_brew()
        cmd = "brew tap caskroom/cask"
        self._bootstrap(cmd)
