package com.shp.tripvision.ui.component

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.ContentScale
import coil3.compose.AsyncImage


//장소 사진. 사진이 없거나, 받는 중이거나, 받지 못하면 청록 바탕에 글자 하나를 보여 준다
@Composable
fun PlaceImage(
    url: String?,
    fallbackText: String,
    modifier: Modifier = Modifier
) {
    Box(
        modifier = modifier.background(MaterialTheme.colorScheme.primaryContainer),
        contentAlignment = Alignment.Center
    ) {
        //대체 화면을 아래에 깔고 사진을 위에 겹친다. 사진이 실패하면 투명하게 남아 대체 화면이 보인다
        Text(
            text = fallbackText.take(1),
            style = MaterialTheme.typography.headlineMedium,
            color = MaterialTheme.colorScheme.onPrimaryContainer
        )
        if(url!=null) {
            AsyncImage(
                model = url.toHttps(),
                contentDescription = null,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize()
            )
        }
    }
}


//TourAPI 사진 주소 일부가 http라서, 평문 통신을 막는 Android에서 안 보인다. 같은 서버가 https도 지원한다
private fun String.toHttps(): String = replaceFirst("http://", "https://")