package com.kryukow.hotelbooking.mapper;

import com.kryukow.hotelbooking.dto.hotel.HotelCreateUpdateRequest;
import com.kryukow.hotelbooking.dto.hotel.HotelResponseDto;
import com.kryukow.hotelbooking.model.Hotel;
import org.mapstruct.Mapping;
import org.mapstruct.Mapper;
import org.mapstruct.ReportingPolicy;


@Mapper(componentModel = "spring", unmappedTargetPolicy = ReportingPolicy.ERROR, uses = RoomMapper.class)
public interface HotelMapper {
    @Mapping(target = "roomsList", source = "rooms")
    HotelResponseDto toResponseDto(Hotel hotel);
    @Mapping(target = "id", ignore = true)
    @Mapping(target = "rating", ignore = true)
    @Mapping(target = "ratingSum", ignore = true)
    @Mapping(target = "version", ignore = true)
    @Mapping(target = "countOfRatings", ignore = true)
    @Mapping(target = "rooms", ignore = true)
    @Mapping(target = "slug", ignore = true)
    @Mapping(target = "timeZone", ignore = true)
    @Mapping(target = "cityCode", ignore = true)
    @Mapping(target = "published", ignore = true)
    @Mapping(target = "demo", ignore = true)
    @Mapping(target = "description", ignore = true)
    @Mapping(target = "latitude", ignore = true)
    @Mapping(target = "longitude", ignore = true)
    @Mapping(target = "photos", ignore = true)
    Hotel toEntity(HotelCreateUpdateRequest dto);
}
