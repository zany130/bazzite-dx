# Allow build scripts to be referenced without being copied into the final image
FROM scratch AS ctx
COPY build_files /
COPY system_files /system_files

# Base Image
FROM ghcr.io/ublue-os/bazzite-deck:stable@sha256:82f61f7fe93abbb5cbe53f0c9cc06b4d6b21282d82dc7a689411ae74325f4843 AS image-base

COPY --from=ctx /system_files /

## Other possible base images include:
# FROM ghcr.io/ublue-os/bazzite:latest
# FROM ghcr.io/ublue-os/bluefin-nvidia:stable
#
# ... and so on, here are more base images
# Universal Blue Images: https://github.com/orgs/ublue-os/packages
# Fedora base image: quay.io/fedora/fedora-bootc:41
# CentOS base images: quay.io/centos-bootc/centos-bootc:stream10

### [IM]MUTABLE /opt
## Some bootable images, like Fedora, have /opt symlinked to /var/opt, in order to
## make it mutable/writable for users. However, some packages write files to this directory,
## thus its contents might be wiped out when bootc deploys an image, making it troublesome for
## some packages. Eg, google-chrome, docker-desktop.
##
## Uncomment the following line if one desires to make /opt immutable and be able to be used
## by the package manager.

# RUN rm /opt && mkdir /opt

### MODIFICATIONS
## make modifications desired in your image and install packages by modifying the build.sh script
## the following RUN directive does all the things required to run "build.sh" as recommended.

RUN --mount=type=bind,from=ctx,source=/,target=/ctx \
    --mount=type=cache,dst=/var/cache \
    --mount=type=cache,dst=/var/log \
    --mount=type=tmpfs,dst=/tmp \
    /ctx/build.sh && \
    \
    # Enforce correct permissions on sensitive files
    chmod 0440 /etc/sudoers.d/1-AllowScripts && \
    chmod 0440 /etc/sudoers.d/zz_install_config_from_GUI && \
    visudo -cf /etc/sudoers.d/zz_install_config_from_GUI && \
    chmod 0644 /etc/pam.d/sshd && \
    chmod 0644 /etc/polkit-1/rules.d/90-plugin-loader.rules && \
    chmod 0644 /etc/ublue-os/topgrade.toml && \
    chmod 0644 /etc/ssh/sshd_config.d/99-bazzite.conf && \
    chmod 0755 /usr/local/sbin/reset-video-port && \
    chmod 0644 /etc/systemd/system/beep-startup.service && \
    # Mark binaries as executable
    chmod +x /usr/lib/systemd/system-sleep/lg-buddy-sleep && \
    chmod +x /usr/libexec/LG_Buddy_Startup && \
    chmod +x /usr/libexec/LG_Buddy_Shutdown && \
    chmod +x /usr/local/sbin/reset-video-port && \
    # Gamescope apps (one systemd service per application)
    chmod 0644 /usr/lib/systemd/user/gamescope-apps.target && \
    chmod 0644 /usr/lib/systemd/user/gamescope-app@.service && \
    chmod 0644 /usr/lib/systemd/user/gamescope-session-plus@ogui-steam.service.d/10-apps.conf && \
    chmod 0644 /etc/gamescope/apps.d/*.conf && \
    chmod 0755 /usr/libexec/gamescope-xvfb-launch

FROM image-base AS kando-build
RUN --mount=type=bind,from=ctx,source=/,target=/ctx \
    --mount=type=cache,dst=/var/cache \
    --mount=type=tmpfs,dst=/tmp \
    bash /ctx/build-kando.sh

FROM image-base AS final
COPY --from=kando-build /kandointegration.so /usr/lib64/qt6/plugins/kwin/effects/plugins/kandointegration.so
RUN bootc container lint
