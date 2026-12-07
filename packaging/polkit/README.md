Pardus ETAP 23 (Debian 12) ships polkit 122, which reads JavaScript rules from
`/etc/polkit-1/rules.d/`. Older releases (polkit 0.105, `.pkla` files) need
`50-tahta-uykuda.pkla` instead – check with `pkaction --version`.
