#!/bin/sh
# Cloudflare Pages のビルドコマンド用。公開するファイルを dist/ にまとめる。
# ここにファイルを足せば、Cloudflare の設定を変えずに公開対象を増やせる。
set -e
rm -rf dist
mkdir dist
cp -r index.html about.html 404.html robots.txt _redirects works privacy assets dist/
