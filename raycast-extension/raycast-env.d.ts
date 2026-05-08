/// <reference types="@raycast/api">

/* 🚧 🚧 🚧
 * This file is auto-generated from the extension's manifest.
 * Do not modify manually. Instead, update the `package.json` file.
 * 🚧 🚧 🚧 */

/* eslint-disable @typescript-eslint/ban-types */

type ExtensionPreferences = {
  /** API URL - Smart Screenshots API server URL */
  "apiUrl": string
}

/** Preferences accessible in all the extension's commands */
declare type Preferences = ExtensionPreferences

declare namespace Preferences {
  /** Preferences accessible in the `recent-screenshots` command */
  export type RecentScreenshots = ExtensionPreferences & {}
  /** Preferences accessible in the `search-screenshots` command */
  export type SearchScreenshots = ExtensionPreferences & {}
  /** Preferences accessible in the `menu-bar` command */
  export type MenuBar = ExtensionPreferences & {}
  /** Preferences accessible in the `open-folder` command */
  export type OpenFolder = ExtensionPreferences & {}
  /** Preferences accessible in the `reprocess` command */
  export type Reprocess = ExtensionPreferences & {}
}

declare namespace Arguments {
  /** Arguments passed to the `recent-screenshots` command */
  export type RecentScreenshots = {}
  /** Arguments passed to the `search-screenshots` command */
  export type SearchScreenshots = {}
  /** Arguments passed to the `menu-bar` command */
  export type MenuBar = {}
  /** Arguments passed to the `open-folder` command */
  export type OpenFolder = {}
  /** Arguments passed to the `reprocess` command */
  export type Reprocess = {}
}

