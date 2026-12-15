package com.shp.tripvision.navigation

import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.material3.adaptive.navigationsuite.NavigationSuiteScaffold
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.res.painterResource
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.navigation.NavDestination.Companion.hasRoute
import androidx.navigation.NavDestination.Companion.hierarchy
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.navigation
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navDeepLink
import androidx.navigation.toRoute
import com.shp.tripvision.ui.originpicker.OriginPickerScreen
import com.shp.tripvision.ui.routedetail.RouteDetailScreen
import com.shp.tripvision.ui.routeedit.RouteEditScreen
import com.shp.tripvision.ui.routeedit.RouteEditViewModel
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
                navigation<RouteEditGraph>(startDestination = RouteEditRoute) {
                    composable<RouteEditRoute> { entry ->
                        val graphEntry =
                            remember(entry) { navController.getBackStackEntry<RouteEditGraph>() }
                        RouteEditScreen(
                            onBackClick = { navController.popBackStack() },
                            onAddPlaceClick = {
                                navController.navigate(PlacePickerRoute) { launchSingleTop = true }
                            },
                            onSaved = { routeId ->
                                if (graphEntry.toRoute<RouteEditGraph>().routeId == 0L) {
                                    navController.navigate(RouteDetailRoute(routeId)) {
                                        popUpTo<RouteEditGraph> { inclusive = true }
                                    }
                                } else {
                                    navController.popBackStack<RouteEditGraph>(inclusive = true)
                                }
                            },
                            onEndpointClick = { isStart ->
                                navController.navigate(OriginPickerRoute(isStart)) { launchSingleTop = true }
                            },
                            viewModel = hiltViewModel(graphEntry)
                        )
                    }
                    composable<PlacePickerRoute> { entry ->
                        val graphEntry =
                            remember(entry) { navController.getBackStackEntry<RouteEditGraph>() }
                        val editViewModel: RouteEditViewModel = hiltViewModel(graphEntry)
                        SearchScreen(
                            onBackClick = { navController.popBackStack() },
                            onAddClick = { place ->
                                // 빠르게 두 번 눌러도 한 번만 추가한다
                                if (navController.popBackStack<PlacePickerRoute>(inclusive = true)) {
                                    editViewModel.addPlace(place)
                                }
                            }
                        )
                    }
                    composable<OriginPickerRoute> { entry ->
                        val graphEntry =
                            remember(entry) { navController.getBackStackEntry<RouteEditGraph>() }
                        val editViewModel: RouteEditViewModel = hiltViewModel(graphEntry)
                        OriginPickerScreen(
                            isStart = entry.toRoute<OriginPickerRoute>().isStart,
                            onBackClick = { navController.popBackStack() },
                            onPick = { endpoint ->
                                // 빠르게 두 번 눌러도 한 번만 넣는다 (장소 추가와 같은 방식)
                                if (navController.popBackStack<OriginPickerRoute>(inclusive = true)) {
                                    editViewModel.onEndpointPicked(endpoint)
                                }
                            }
                        )
                    }
                }
                composable<RouteListRoute> {
                    RouteListScreen(
                        onRouteClick = { routeId ->
                            navController.navigate(RouteDetailRoute(routeId))
                        },
                        onAddClick = { navController.navigate(RouteEditGraph()) })
                }

                //알림을 누르면 이 화면으로 바로 온다. 뒤로 가면 경로 목록(그래프의 시작 화면)이 나온다
                composable<RouteDetailRoute>(
                    deepLinks = listOf(navDeepLink<RouteDetailRoute>(basePath = ROUTE_DEEP_LINK))
                ) {
                    RouteDetailScreen(
                        onBackClick = { navController.popBackStack() },
                        onEditClick = { routeId -> navController.navigate(RouteEditGraph(routeId)) }
                    )
                }
            }
            composable<SearchRoute> { SearchScreen() }
            composable<SettingsRoute> { SettingsScreen() }
        }
    }
}