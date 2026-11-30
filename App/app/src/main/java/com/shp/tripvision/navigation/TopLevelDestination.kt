package com.shp.tripvision.navigation

import androidx.annotation.DrawableRes
import com.shp.tripvision.R

enum class TopLevelDestination(
    val label: String,
    @DrawableRes val icon: Int,
    val route: Any
) {
    ROUTES("내 경로", R.drawable.ic_home, RouteListRoute),
    SEARCH("탐색", R.drawable.ic_favorite, SearchRoute),
    SETTINGS("설정", R.drawable.ic_account_box, SettingsRoute)
}