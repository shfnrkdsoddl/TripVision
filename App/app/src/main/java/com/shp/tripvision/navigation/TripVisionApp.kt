package com.shp.tripvision.navigation

import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.material3.adaptive.navigationsuite.NavigationSuiteScaffold
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.res.painterResource
import androidx.navigation.NavDestination.Companion.hasRoute
import androidx.navigation.NavDestination.Companion.hierarchy
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.navigation
import androidx.navigation.compose.rememberNavController
import com.shp.tripvision.ui.routedetail.RouteDetailScreen
import com.shp.tripvision.ui.routeedit.RouteEditScreen
import com.shp.tripvision.ui.routelist.RouteListScreen
import com.shp.tripvision.ui.search.SearchScreen
import com.shp.tripvision.ui.settings.SettingsScreen

@Composable
fun TripVisionApp() {
    val navController = rememberNavController()
    val backStackEntry by navController.currentBackStackEntryAsState()
    val currentDestination = backStackEntry?.destination

    NavigationSuiteScaffold(
        navigationSuiteItems = {
            TopLevelDestination.entries.forEach { dest ->
                item(
                    icon = {
                        Icon(painterResource(dest.icon), contentDescription = dest.label)
                    },
                    label = { Text(dest.label) },
                    selected = currentDestination?.hierarchy?.any { it.hasRoute(dest.route::class) } == true,
                    onClick = {
                        navController.navigate(dest.route) {
                            popUpTo(navController.graph.findStartDestination().id) {
                                saveState = true
                            }
                            launchSingleTop = true
                            restoreState = true
                        }
                    }
                )
            }
        }
    ) {
        NavHost(navController = navController, startDestination = RoutesTab) {
            navigation<RoutesTab>(startDestination = RouteListRoute) {
                composable<RouteListRoute> {
                    RouteListScreen(
                        onRouteClick = { routeId ->
                            navController.navigate(RouteDetailRoute(routeId))
                        },
                        onAddClick = { navController.navigate(RouteEditRoute) })
                }
                composable<RouteEditRoute> {
                    RouteEditScreen(
                        onBackClick = { navController.popBackStack() },
                        onSaved = { routeId ->
                            navController.navigate(RouteDetailRoute(routeId)) {
                                popUpTo<RouteEditRoute> { inclusive = true }
                            }
                        }
                    )
                }
                composable<RouteDetailRoute> {
                    RouteDetailScreen(onBackClick = { navController.popBackStack() })
                }
            }
            composable<SearchRoute> { SearchScreen() }
            composable<SettingsRoute> { SettingsScreen() }
        }
    }
}